"""
C7 + C2: the job tracker agent asks the text generation model to sort an email
when the rules are not sure. Uses a fake model, so no AI is needed.
"""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from backend.job_tracker.dependent import email_sorter
from backend.job_tracker.independent.email_classifier import JobStatus, classify_email
from backend.job_tracker.independent.email_prompts import (
    build_email_prompt,
    combine,
    needs_llm,
    parse_email_answer,
)
from backend.main import app
from backend.text_generation.independent.llm_providers import LLMError, LLMProvider
from configuration.settings import settings

client = TestClient(app)


class FakeLLM(LLMProvider):
    name = "fake"

    def __init__(self, answer: str = "", fail: bool = False) -> None:
        super().__init__(model="fake-model")
        self.answer, self.fail, self.calls = answer, fail, []

    def generate(self, system: str, prompt: str) -> str:
        self.calls.append(prompt)
        if self.fail:
            raise LLMError("model is offline")
        return self.answer


@pytest.fixture
def fake_llm(monkeypatch):
    def install(answer: str = "", fail: bool = False, mode: str = "hybrid") -> FakeLLM:
        llm = FakeLLM(answer, fail)
        monkeypatch.setattr(email_sorter, "get_llm", lambda: llm)
        monkeypatch.setattr(email_sorter, "settings", dataclasses.replace(settings, email_classifier=mode))
        return llm
    return install


# ---- pure helpers ---------------------------------------------------------------
def test_parse_email_answer():
    assert parse_email_answer('{"is_job": true, "status": "Interview in progress", "reason": "call"}') == {
        "is_job": True, "status": JobStatus.INTERVIEW, "reason": "call"}
    # JSON inside other words, short status names
    got = parse_email_answer('Sure! ```json\n{"is_job": true, "status": "offer", "reason": "x"}\n```')
    assert got["status"] == JobStatus.SUCCESSFUL
    assert parse_email_answer('{"is_job": true, "status": null}')["status"] is None
    assert parse_email_answer('{"is_job": false, "status": "Rejected"}')["status"] is None
    assert parse_email_answer('{"is_job": true, "status": "Maybe later"}') is None  # unknown status: no guess
    assert parse_email_answer("I think it is an interview") is None
    assert parse_email_answer('{"is_job": "yes"}') is None


def test_prompt_keeps_only_a_short_snippet():
    prompt = build_email_prompt("Hello", "a@b.com", "word " * 1000)
    assert "Subject: Hello" in prompt and len(prompt) < 1000


def test_when_the_model_is_asked():
    sure = classify_email("Interview invitation - Developer", "Shopify Careers <jobs@shopify.com>")
    unsure = classify_email("Update on your candidacy", "Jane <jane@maple.ca>", "About the role you applied for")
    private = classify_email("Dinner on Friday?", "mom@gmail.com", "Bring the salad")
    assert not needs_llm(sure, "hybrid") and needs_llm(sure, "llm")
    assert needs_llm(unsure, "hybrid") and not needs_llm(unsure, "rules")
    # No job signal at all: never sent to the model, in any mode (risk R9)
    assert private["signals"] == 0
    assert not needs_llm(private, "hybrid") and not needs_llm(private, "llm")


def test_combine_prefers_the_model_and_falls_back_to_the_rules():
    rules = classify_email("Update on your candidacy", "Jane <jane@maple.ca>", "About the role")
    assert combine(rules, None, "fake:m")["classified_by"] == "rules"
    ai = combine(rules, {"is_job": True, "status": JobStatus.INTERVIEW, "reason": "asks for a call"}, "fake:m")
    assert ai["is_job"] and ai["status"] == JobStatus.INTERVIEW and ai["classified_by"] == "fake:m"
    assert ai["reason"] == "AI: asks for a call"
    no = combine(rules, {"is_job": False, "status": None, "reason": "job alert"}, "fake:m")
    assert no["is_job"] is False and no["status"] is None


# ---- sort_email with a (fake) model -------------------------------------------------
def test_unsure_email_is_sorted_by_the_model(fake_llm):
    llm = fake_llm('{"is_job": true, "status": "Interview in progress", "reason": "wants to talk"}')
    r = email_sorter.sort_email("Update on your candidacy", "Jane <jane@maple.ca>", "We would love to chat about the role")
    assert r["is_job"] and r["status"] == JobStatus.INTERVIEW
    assert r["classified_by"] == "fake:fake-model" and r["llm_tried"] and len(llm.calls) == 1


def test_clear_email_does_not_wait_for_the_model(fake_llm):
    llm = fake_llm('{"is_job": false, "status": null}')
    r = email_sorter.sort_email("Thank you for applying!", "Maple @ Workday <maple@myworkday.com>")
    assert r["status"] == JobStatus.APPLIED and r["classified_by"] == "rules" and llm.calls == []


def test_private_email_never_reaches_the_model(fake_llm):
    llm = fake_llm('{"is_job": true, "status": "Successful"}', mode="llm")
    r = email_sorter.sort_email("Dinner on Friday?", "mom@gmail.com", "Bring the salad")
    assert r["is_job"] is False and llm.calls == []


def test_model_offline_keeps_the_rules_answer(fake_llm):
    fake_llm(fail=True)
    r = email_sorter.sort_email("Update on your candidacy", "Jane <jane@maple.ca>", "About the role")
    assert r["classified_by"] == "rules" and r["llm_tried"] is True


def test_model_says_job_alert_is_not_an_application(fake_llm):
    fake_llm('{"is_job": false, "status": null, "reason": "job alert for other jobs"}', mode="llm")
    r = email_sorter.sort_email("New jobs for you: Developer roles", "LinkedIn Job Alerts <jobalerts@linkedin.com>",
                                "10 new positions match your search")
    assert r["is_job"] is False


# ---- through the tracker API ----------------------------------------------------------
def test_tracker_uses_the_model_for_an_unsure_email(fake_llm):
    job = client.post("/api/tracker/jobs", json={"title": "Data Analyst", "company": "Lakeview Labs"}).json()
    fake_llm('{"is_job": true, "status": "Interview in progress", "reason": "invites to a call"}')
    r = client.post("/api/tracker/emails", json={
        "subject": "Lakeview Labs - a quick chat?",
        "sender": "Lakeview Labs Recruiting <people@lakeviewlabs.ca>",
        "snippet": "Thanks for your interest in the Data Analyst role. Could we talk on Tuesday?",
    }).json()
    assert r["is_job"] and r["job_id"] == job["id"]
    assert r["status"] == "Interview in progress" and r["status_changed"] is True
    assert r["classified_by"] == "fake:fake-model"
    detail = client.get(f"/api/tracker/jobs/{job['id']}").json()
    assert detail["status"] == "Interview in progress"
    assert detail["emails"][-1]["classified_by"] == "fake:fake-model"


def test_job_board_alert_is_never_sent_to_the_model(fake_llm):
    """A model that wrongly says 'interview' must not move a job because of a LinkedIn job alert."""
    llm = fake_llm('{"is_job": true, "status": "Interview in progress", "reason": "mentions a job"}', mode="hybrid")
    r = email_sorter.sort_email("Software Developer jobs in Ottawa: 25 new jobs",
                                "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>",
                                "Apply now to Junior Developer at Maple Software and more.")
    assert r["is_job"] is False and llm.calls == []
