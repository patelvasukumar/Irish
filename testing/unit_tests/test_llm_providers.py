"""C2: the Claude API provider (the model named in the proposal) - request and answer, without a real key."""
import httpx
import pytest

from backend.text_generation.dependent.llm_factory import get_llm
from backend.text_generation.independent import llm_providers
from backend.text_generation.independent.llm_providers import ClaudeProvider, LLMError


class FakeResponse:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code, self._body = status, body
        self.request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def json(self) -> dict:
        return self._body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=self.request,
                                        response=httpx.Response(self.status_code, json=self._body, request=self.request))


def test_claude_request_and_answer(monkeypatch):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, json=json)
        return FakeResponse(200, {"content": [{"type": "text", "text": "  Tailored resume  "}]})

    monkeypatch.setattr(llm_providers.httpx, "post", fake_post)
    llm = ClaudeProvider("https://api.anthropic.com/v1", "test-key", model="claude-haiku-5-5", max_tokens=1000)
    assert llm.generate("You write resumes.", "Resume + posting") == "Tailored resume"
    assert sent["url"] == "https://api.anthropic.com/v1/messages"
    assert sent["headers"]["x-api-key"] == "test-key" and sent["headers"]["anthropic-version"] == "2023-06-01"
    assert sent["json"]["system"] == "You write resumes."
    assert sent["json"]["messages"] == [{"role": "user", "content": "Resume + posting"}]
    assert sent["json"]["model"] == "claude-haiku-5-5" and sent["json"]["max_tokens"] == 1000


def test_claude_errors_are_clear(monkeypatch):
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        ClaudeProvider("https://api.anthropic.com/v1", "", model="m").generate("s", "p")
    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
    with pytest.raises(LLMError, match="401: invalid x-api-key"):
        ClaudeProvider("https://api.anthropic.com/v1", "bad", model="m").generate("s", "p")


def test_factory_builds_claude_from_the_settings_file():
    for name in ("claude", "anthropic"):
        llm = get_llm(name)
        assert isinstance(llm, ClaudeProvider) and llm.describe()["provider"] == "claude"


def test_tailor_falls_back_to_the_template_without_a_claude_key():
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    resume = client.post("/api/resumes/text", json={"name": "r", "text": "Alex\nSkills\nPython, SQL, Git, React"}).json()
    posting = client.post("/api/postings/text", json={"text": "Job Title: Developer\nCompany: Acme\nPython and SQL"}).json()
    r = client.post("/api/tailor", json={"posting_id": posting["id"], "resume_id": resume["id"], "provider": "claude"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["llm"]["provider"] == "stub" and "ANTHROPIC_API_KEY" in (body["warning"] or "")


# ---- 8 Dec 2026: new models reject old request fields; retired models ---------------------------
def test_claude_request_has_no_sampling_parameters(monkeypatch):
    """Claude Haiku 5.5 (the default ANTHROPIC_MODEL) answers 400 when temperature/top_p/top_k are sent."""
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(json=json)
        return FakeResponse(200, {"content": [{"type": "thinking", "thinking": "", "signature": "x"},
                                              {"type": "text", "text": "# Alex\n## Skills"}], "stop_reason": "end_turn"})

    monkeypatch.setattr(llm_providers.httpx, "post", fake_post)
    llm = get_llm("claude")
    llm.api_key = "test-key"
    assert llm.generate("s", "p") == "# Alex\n## Skills"  # the thinking block is skipped
    assert not {"temperature", "top_p", "top_k"} & set(sent["json"])
    assert sent["json"]["max_tokens"] >= 8000  # room for thinking + the resume


def test_claude_refusal_and_cut_off_answers_are_errors(monkeypatch):
    llm = ClaudeProvider("https://api.anthropic.com/v1", "k", model="claude-haiku-5-5")
    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        200, {"content": [], "stop_reason": "refusal"}))
    with pytest.raises(LLMError, match="declined"):
        llm.generate("s", "p")
    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        200, {"content": [{"type": "thinking", "thinking": ""}], "stop_reason": "max_tokens"}))
    with pytest.raises(LLMError, match="ANTHROPIC_MAX_TOKENS"):
        llm.generate("s", "p")


def test_retired_model_error_names_the_setting(monkeypatch):
    from backend.text_generation.independent.llm_providers import GeminiProvider, OpenAICompatibleProvider

    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        404, {"error": {"message": "The model `llama-3.1-8b-instant` has been decommissioned"}}))
    groq = OpenAICompatibleProvider("groq", "https://api.groq.com/openai/v1", "k", model="llama-3.1-8b-instant")
    with pytest.raises(LLMError, match="GROQ_MODEL.*retired"):
        groq.generate("s", "p")
    gem = GeminiProvider("https://x/v1beta", "k", model="gemini-2.0-flash")
    with pytest.raises(LLMError, match="GEMINI_MODEL"):
        gem.generate("s", "p")


def test_empty_answers_are_errors_not_crashes(monkeypatch):
    from backend.text_generation.independent.llm_providers import GeminiProvider, OpenAICompatibleProvider

    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        200, {"choices": [{"message": {"content": None}, "finish_reason": "length"}]}))
    with pytest.raises(LLMError, match="empty answer"):
        OpenAICompatibleProvider("groq", "https://x", "k", model="m").generate("s", "p")
    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        200, {"candidates": [{"finishReason": "SAFETY"}]}))
    with pytest.raises(LLMError, match="SAFETY"):
        GeminiProvider("https://x", "k", model="m").generate("s", "p")
    monkeypatch.setattr(llm_providers.httpx, "post", lambda *a, **k: FakeResponse(
        200, {"candidates": [{"content": {"parts": [{"text": "plan", "thought": True}, {"text": "Answer"}]}}]}))
    assert GeminiProvider("https://x", "k", model="m").generate("s", "p") == "Answer"


def test_default_models_are_not_retired_ones():
    from configuration.settings import settings

    assert settings.groq_model != "llama-3.1-8b-instant"
    assert settings.gemini_model != "gemini-2.0-flash"


def test_empty_values_in_env_use_the_defaults(monkeypatch):
    """NAME= in .env (copied from .env.example and left empty) must not break the backend."""
    import runpy

    import configuration.settings as cfg

    for name in ("LLM_PROVIDER", "HISTORY_DIR", "LLM_FALLBACK_TO_STUB", "MAILBOX_CHECK_MINUTES", "FOLLOW_UP_MAX"):
        monkeypatch.setenv(name, "")
    fresh = runpy.run_path(cfg.__file__)["settings"]  # a fresh copy; the app's settings are not touched
    assert fresh.llm_provider == "ollama" and fresh.history_dir.name == "history"
    assert fresh.llm_fallback_to_stub is True and fresh.mailbox_check_minutes == 30 and fresh.follow_up_max == 2
    monkeypatch.setenv("FOLLOW_UP_MAX", "two")
    with pytest.raises(ValueError, match="FOLLOW_UP_MAX"):
        runpy.run_path(cfg.__file__)
