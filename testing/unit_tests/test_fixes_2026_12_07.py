"""
Regression tests for the problems found in the browser test of 7 Dec 2026
(testing/text/test_results_2026-12-07.md), and the Gmail API mailbox (C7).
"""
import base64
import dataclasses
import sys
import threading
import types
from email.message import EmailMessage
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.job_tracker.dependent import gmail_api, mailbox
from backend.main import app
from backend.semantic_match.independent import embedder as embedder_mod
from backend.semantic_match.independent.embedder import Embedder, EmbeddingUnavailable

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")


# ---- Bug 1: every upload waited ~40 s when the embedding model could not be downloaded --------
@pytest.fixture
def broken_fastembed(monkeypatch):
    calls = {"n": 0}

    class Broken:
        def __init__(self, *a, **k):
            calls["n"] += 1
            raise ValueError("Could not load model from any source.")

    monkeypatch.setitem(sys.modules, "fastembed", types.SimpleNamespace(TextEmbedding=Broken))
    return calls


def test_a_failed_model_load_is_remembered(broken_fastembed):
    e = Embedder("BAAI/bge-small-en-v1.5", retry_after_seconds=600)
    for _ in range(3):
        with pytest.raises(EmbeddingUnavailable):
            e.embed("hello")
    assert broken_fastembed["n"] == 1  # tried once, not on every request
    assert e.state.startswith("unavailable")
    assert e.warm_up().startswith("unavailable")


def test_a_failed_model_load_is_tried_again_later(broken_fastembed, monkeypatch):
    e = Embedder("m", retry_after_seconds=600)
    with pytest.raises(EmbeddingUnavailable):
        e.embed("x")
    now = embedder_mod.time.monotonic()
    monkeypatch.setattr(embedder_mod.time, "monotonic", lambda: now + 601)
    with pytest.raises(EmbeddingUnavailable):
        e.embed("x")
    assert broken_fastembed["n"] == 2


def test_requests_do_not_wait_while_the_model_loads():
    e = Embedder("m")
    e._lock.acquire()  # another thread is downloading the model
    try:
        assert e.state == "loading"
        done = threading.Event()

        def call():
            with pytest.raises(EmbeddingUnavailable, match="still loading"):
                e.embed("x")
            done.set()

        threading.Thread(target=call).start()
        assert done.wait(2), "embed() waited for the lock"
    finally:
        e._lock.release()


def test_upload_is_quick_when_semantic_match_cannot_start(monkeypatch, broken_fastembed):
    from backend.semantic_match.dependent import semantic_service as semantic

    monkeypatch.setattr(semantic, "settings", dataclasses.replace(semantic.settings, embeddings_enabled=True))
    semantic.reset()
    try:
        for _ in range(3):
            r = client.post("/api/resumes/upload", files={"file": ("r.txt", RESUME.encode(), "text/plain")})
            assert r.status_code == 200
        assert broken_fastembed["n"] == 1
        assert semantic.model_state().startswith("unavailable")
    finally:
        semantic.reset()


# ---- Bug 2: "you may have applied already" only worked with the embedding model ----------------
def _posting(text=POSTING, url=None):
    r = client.post("/api/postings/text", json={"text": text, "url": url})
    assert r.status_code == 200, r.text
    return r.json()


def test_same_job_saved_twice_is_found_without_the_model():
    text = POSTING.replace("Job Title: Junior Full Stack Developer", "Job Title: Junior Full Stack Developer (dup A)", 1)
    first = _posting(text)
    second = _posting(text)
    dup = client.get(f"/api/postings/{second['id']}/duplicates").json()
    assert dup["available"] is True and dup["method"] == "exact"
    assert dup["duplicates"][0]["posting_id"] == first["id"]
    assert dup["already_applied"] is False


def test_job_added_by_hand_counts_as_already_applied():
    text = POSTING.replace("Job Title: Junior Full Stack Developer", "Job Title: Junior Full Stack Developer (dup B)", 1)
    posting = _posting(text)
    job = client.post("/api/tracker/jobs", json={"title": posting["title"], "company": posting["company"]}).json()
    dup = client.get(f"/api/postings/{posting['id']}/duplicates").json()
    assert dup["already_applied"] is True
    assert dup["duplicates"][0]["applications"][0]["job_id"] == job["id"]


# ---- Bug 3: applying again to a job already in the tracker kept the job without its link -------
def test_second_application_fills_in_what_the_tracker_job_did_not_know():
    text = POSTING.replace("Job Title: Junior Full Stack Developer", "Job Title: Junior Full Stack Developer (dup C)", 1)
    by_hand = _posting(text)
    job = client.post("/api/tracker/jobs", json={"title": by_hand["title"], "company": by_hand["company"]}).json()
    assert job["url"] is None
    resume = client.post("/api/resumes/upload", files={"file": ("r.txt", RESUME.encode(), "text/plain")}).json()
    posting = _posting(text, url="https://careers.example.ca/jobs/dup-c")
    tailored = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    application = client.post("/api/applications", json={
        "resume_id": resume["id"], "resume_source": "upload", "posting_id": posting["id"],
        "match_score": 60, "tailored_id": tailored["id"]}).json()
    out = client.post(f"/api/applications/{application['id']}/submit").json()
    assert out["already_applied"] is True and out["job"]["id"] == job["id"]
    after = client.get(f"/api/tracker/jobs/{job['id']}").json()
    assert after["url"] == "https://careers.example.ca/jobs/dup-c"
    assert after["resume_id"] == tailored["id"] and after["city"] == "Ottawa"


# ---- Gmail API mailbox (C7, read-only) ------------------------------------------------------------
def _raw(subject, sender, body, message_id):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["Message-ID"] = subject, sender, message_id
    msg["Date"] = "Tue, 01 Dec 2026 10:00:00 -0500"
    msg.set_content(body, subtype="html")
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


class FakeGmailMessages:
    """Stands in for users().messages() of the Gmail API client: list + get(format=raw) only."""

    def __init__(self, emails):
        self.emails = emails  # newest first, like Gmail
        self.calls = []

    def list(self, **kw):
        self.calls.append(("list", kw))
        assert kw["userId"] == "me" and kw["q"].startswith("newer_than:")
        assert "-in:sent" in kw["q"] and "-in:drafts" in kw["q"]  # the user's own emails are not read
        return types.SimpleNamespace(execute=lambda: {"messages": [{"id": i} for i, _ in self.emails]})

    def get(self, **kw):
        self.calls.append(("get", kw))
        assert kw["format"] == "raw"
        raw = dict(self.emails)[kw["id"]]
        return types.SimpleNamespace(execute=lambda: {"id": kw["id"], "raw": raw})


class FakeGmailService:
    def __init__(self, messages: FakeGmailMessages):
        self._messages = messages

    def users(self):
        return self

    def messages(self):
        return self._messages


def test_gmail_api_mailbox_updates_the_tracker(monkeypatch):
    job = client.post("/api/tracker/jobs", json={"title": "Platform Engineer", "company": "Larch Robotics"}).json()
    fake = FakeGmailMessages([
        ("g2", _raw("Interview invitation - Platform Engineer", "Larch Robotics Careers <jobs@larchrobotics.ca>",
                    "<p>We would like to schedule an interview with you.</p>", "<l-2@larch>")),
        ("g1", _raw("Your weekly newsletter", "news@example.com", "<p>Top stories this week</p>", None)),
    ])
    monkeypatch.setattr(gmail_api, "_service", lambda: FakeGmailService(fake))
    monkeypatch.setattr(gmail_api, "is_configured", lambda: True)
    monkeypatch.setattr(mailbox, "settings", dataclasses.replace(mailbox.settings, mailbox_provider="auto"))

    assert mailbox.provider() == "gmail_api"
    out = client.post("/api/tracker/check-mailbox").json()
    assert out["provider"] == "gmail_api" and out["checked"] == 2 and out["job_emails"] == 1
    detail = client.get(f"/api/tracker/jobs/{job['id']}").json()
    assert detail["status"] == "Interview in progress"
    assert detail["emails"][0]["link"] == "https://mail.google.com/mail/u/0/#all/g2"
    # Only read-only calls were made, and the oldest email was read first.
    assert [c[0] for c in fake.calls] == ["list", "get", "get"]
    assert [c[1]["id"] for c in fake.calls if c[0] == "get"] == ["g1", "g2"]
    # The same emails again: nothing new (an email without a Message-ID is not read twice either).
    assert client.post("/api/tracker/check-mailbox").json()["job_emails"] == 0
    assert client.get("/api/health").json()["mailbox"] == "connected (Gmail API, read-only)"


def test_gmail_scope_is_read_only():
    assert gmail_api.SCOPES == ["https://www.googleapis.com/auth/gmail.readonly"]


def test_mailbox_provider_choice(monkeypatch):
    monkeypatch.setattr(gmail_api, "is_configured", lambda: False)
    monkeypatch.setattr(mailbox, "settings", dataclasses.replace(mailbox.settings, imap_user="", imap_password=""))
    assert mailbox.provider() == ""
    monkeypatch.setattr(mailbox, "settings", dataclasses.replace(mailbox.settings, imap_user="a@b.c", imap_password="x"))
    assert mailbox.provider() == "imap"
    monkeypatch.setattr(gmail_api, "is_configured", lambda: True)
    assert mailbox.provider() == "gmail_api"
    monkeypatch.setattr(mailbox, "settings", dataclasses.replace(mailbox.settings, mailbox_provider="imap"))
    assert mailbox.provider() == "imap"


# ---- delete from history: a file name never works as a wildcard ------------------------------------
def test_delete_by_name_is_not_a_wildcard():
    from configuration.local_delete import delete_resume
    from configuration.local_save import save_resume

    keep = save_resume("Wildcard Test Co", "keep_me", "Resume text", "txt")
    assert delete_resume("*") == []
    assert delete_resume("*.txt") == []
    assert keep.is_file()
    assert delete_resume("keep_me.txt") == ["Wildcard_Test_Co/keep_me.txt"]


# ---- Bug 5: the skill graph counted the same job twice when it was read again ---------------
def test_same_job_read_twice_is_learned_once():
    from backend.graph_rag.dependent import graph_service
    from backend.graph_rag.independent.skill_graph import job_key

    text = POSTING.replace("Job Title: Junior Full Stack Developer", "Job Title: Graph Dedupe Developer", 1)
    graph = graph_service.get_graph()
    first = _posting(text)
    learned = graph.stats()["postings_learned"]
    second = _posting(text)  # the same job read again (e.g. a new application)
    assert graph.stats()["postings_learned"] == learned
    assert job_key(first) == job_key(second)
    # One job is not "asked together in 2 job postings": nothing is learned from a single job.
    assert graph.asked_together("Docker").get("AWS", 0) <= sum(
        1 for p in client.get("/api/postings").json() if p.get("title") != "Graph Dedupe Developer"
        and "Docker" in p["analysis"]["skills"] and "AWS" in p["analysis"]["skills"]) + 1
    # Deleting one saved copy keeps the job; deleting the last copy forgets it.
    client.delete(f"/api/postings/{second['id']}")
    assert graph.stats()["postings_learned"] == learned
    client.delete(f"/api/postings/{first['id']}")
    assert graph.stats()["postings_learned"] == learned - 1


def test_job_key():
    from backend.graph_rag.independent.skill_graph import job_key

    assert job_key({"id": "1", "url": "https://x.ca/jobs/7/#top"}) == job_key({"id": "2", "url": "https://X.ca/jobs/7"})
    assert job_key({"id": "1", "company": "Maple  Software", "title": "Dev"}) == \
        job_key({"id": "2", "company": "maple software", "title": "dev"})
    assert job_key({"id": "1", "company": "Maple", "title": "Dev"}) != job_key({"id": "2", "company": "Oak", "title": "Dev"})
    assert job_key({"id": "abc"}) == "abc"
    # The same job from its link and as pasted text
    assert job_key({"id": "1", "company": "Maple", "title": "Dev", "url": "https://maple.ca/jobs/1"}) == \
        job_key({"id": "2", "company": "Maple", "title": "Dev", "url": None})


def test_old_duplicates_are_removed_from_the_graph():
    from backend.graph_rag.independent.skill_graph import SkillGraph

    g = SkillGraph()
    g.learn_posting("old-row-1", "Dev", ["Rust", "Kafka"])
    g.learn_posting("old-row-2", "Dev", ["Rust", "Kafka"])
    g.learn_posting("job:maple|dev", "Dev", ["Rust", "Kafka"])
    assert g.keep_only({"job:maple|dev"}) == 2
    assert g.stats()["postings_learned"] == 1 and g.asked_together("Rust") == {"Kafka": 1}
