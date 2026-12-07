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
