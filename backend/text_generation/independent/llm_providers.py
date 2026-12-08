"""
C2 - LLM providers. Free options first:

    ollama  - free, runs on the laptop, no key      (default)
    groq    - free tier, hosted, needs GROQ_API_KEY
    gemini  - free tier, hosted, needs GEMINI_API_KEY
    claude  - Claude API from Anthropic (the model named in our proposal), needs ANTHROPIC_API_KEY
    stub    - offline template writer, no AI (always works; used for tests)

Each provider has the same `generate(system, prompt) -> str` method, so the
model can be changed in configuration/settings.py (demo step 8).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import httpx


class LLMError(Exception):
    pass


def _error_detail(response: httpx.Response) -> str:
    """The provider's own error message ("model ... not found"), if the answer has one."""
    try:
        body = response.json()
    except ValueError:
        return (response.text or "").strip()[:300]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or "")[:300]
    if isinstance(error, str):
        return error[:300]
    return ""


def _http_error(provider: str, exc: httpx.HTTPStatusError, model: str, model_setting: str) -> LLMError:
    """A clear message for a refused request; a 404 usually means a retired or misspelled model."""
    status = exc.response.status_code
    detail = _error_detail(exc.response)
    hint = ""
    if status == 404 or (status == 400 and "model" in detail.lower()):
        hint = f" Check {model_setting} in .env (now '{model}'): the model may be retired or misspelled."
    elif status in (401, 403):
        hint = " Check the API key in .env."
    elif status == 429:
        hint = " The free limit was reached; wait a minute or use another provider."
    return LLMError(f"{provider} error {status}: {detail or exc}.{hint}")


def _text_or_error(provider: str, text: str | None, why: str = "") -> str:
    """The answer's text; an empty answer is an error (so the offline template is used instead)."""
    text = (text or "").strip()
    if not text:
        raise LLMError(f"{provider} returned an empty answer{f' ({why})' if why else ''}.")
    return text


class LLMProvider(ABC):
    name: str = "base"

    def __init__(self, model: str = "", temperature: float = 0.3, timeout: float = 120.0) -> None:
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    @abstractmethod
    def generate(self, system: str, prompt: str) -> str: ...

    def describe(self) -> dict:
        return {"provider": self.name, "model": self.model}


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, **kw) -> None:
        super().__init__(**kw)
        self.base_url = base_url.rstrip("/")

    def generate(self, system: str, prompt: str) -> str:
        try:
            r = httpx.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "options": {"temperature": self.temperature},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            return _text_or_error("Ollama", r.json()["message"]["content"])
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Ollama is not running at {self.base_url}. Install it from https://ollama.com "
                f"and run: ollama pull {self.model}"
            ) from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise LLMError(f"Ollama does not have the model '{self.model}'. Run: ollama pull {self.model} "
                               f"(or change OLLAMA_MODEL in .env).") from exc
            raise _http_error("Ollama", exc, self.model, "OLLAMA_MODEL") from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise LLMError(f"Ollama error: {exc}") from exc


class OpenAICompatibleProvider(LLMProvider):
    """Works with Groq (and any other OpenAI-compatible free endpoint)."""

    def __init__(self, name: str, base_url: str, api_key: str, **kw) -> None:
        super().__init__(**kw)
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def generate(self, system: str, prompt: str) -> str:
        if not self.api_key:
            raise LLMError(f"{self.name.upper()}_API_KEY is not set in .env")
        try:
            r = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": self.temperature,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            choice = r.json()["choices"][0]
            return _text_or_error(self.name, choice["message"].get("content"), choice.get("finish_reason") or "")
        except httpx.HTTPStatusError as exc:
            raise _http_error(self.name, exc, self.model, f"{self.name.upper()}_MODEL") from exc
        except (httpx.HTTPError, KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
            raise LLMError(f"{self.name} error: {exc}") from exc


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, base_url: str, api_key: str, **kw) -> None:
        super().__init__(**kw)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def generate(self, system: str, prompt: str) -> str:
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not set in .env")
        try:
            r = httpx.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                headers={"x-goog-api-key": self.api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": self.temperature},
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            candidate = r.json()["candidates"][0]
            parts = (candidate.get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            return _text_or_error("Gemini", text, candidate.get("finishReason") or "")
        except httpx.HTTPStatusError as exc:
            raise _http_error("Gemini", exc, self.model, "GEMINI_MODEL") from exc
        except (httpx.HTTPError, KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
            raise LLMError(f"Gemini error: {exc}") from exc


class ClaudeProvider(LLMProvider):
    """
    Claude API (Anthropic Messages API) - https://docs.claude.com/

    No temperature is sent: Claude Haiku 5.5 and the other 5.x models reject the
    sampling parameters (temperature, top_p, top_k) with a 400 error. These models
    may think before they answer, and thinking counts toward max_tokens, so the
    answer is read from the "text" blocks only and max_tokens leaves room for both.
    """

    name = "claude"

    def __init__(self, base_url: str, api_key: str, max_tokens: int = 16000,
                 api_version: str = "2023-06-01", **kw) -> None:
        super().__init__(**kw)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.max_tokens = max_tokens
        self.api_version = api_version

    def generate(self, system: str, prompt: str) -> str:
        if not self.api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set in .env")
        try:
            r = httpx.post(
                f"{self.base_url}/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": self.api_version,
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": self.max_tokens,
                    "system": system,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            body = r.json()
            text = "".join(b.get("text", "") for b in body["content"] if b.get("type") == "text")
            stop = body.get("stop_reason") or ""
            if stop == "refusal":
                raise LLMError("Claude API declined this request (stop_reason: refusal).")
            if not text.strip() and stop == "max_tokens":
                raise LLMError("Claude API stopped before it wrote the answer: raise ANTHROPIC_MAX_TOKENS in .env.")
            return _text_or_error("Claude API", text, stop)
        except httpx.HTTPStatusError as exc:
            detail = _error_detail(exc.response)
            hint = ""
            if exc.response.status_code == 404:
                hint = f" Check ANTHROPIC_MODEL in .env (now '{self.model}')."
            raise LLMError(f"Claude API error {exc.response.status_code}: {detail or exc}{hint}") from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise LLMError(f"Claude API error: {exc}") from exc


class StubProvider(LLMProvider):
    """
    Offline fallback. It does not call an AI model; the resume writer detects
    this provider and builds the tailored resume from a template instead.
    """

    name = "stub"

    def generate(self, system: str, prompt: str) -> str:
        raise LLMError("stub provider does not generate free text")
