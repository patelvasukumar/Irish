"""Follow-up reminders (C7) and the follow-up email (C2), with the offline stub writer."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from backend.job_tracker.independent.followup_rules import follow_up_state
from backend.main import app
from backend.storage.dependent.store import JOBS, get_store
from backend.text_generation.independent.followup_prompts import parse_email

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")
NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def _ago(days: int) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def _days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


# ---- rules ---------------------------------------------------------------------------
def test_due_only_after_enough_days_with_no_reply():
    job = {"status": "Applied", "applied_at": _ago(8)}
    s = follow_up_state(job, [], now=NOW)
    assert s["due"] and s["reason"] == "due" and s["days_since"] == 8
    s = follow_up_state({"status": "Applied", "applied_at": _ago(3)}, [], now=NOW)
    assert not s["due"] and s["reason"] == "waiting" and s["due_at"].startswith("2026-12-02")  # applied Nov 25 + 7 days


def test_replies_status_mute_and_limit():
    job = {"status": "Applied", "applied_at": _ago(10)}
    ack = {"detected_status": "Applied", "received_at": _ago(9)}       # "we received your application"
    reply = {"detected_status": None, "received_at": _ago(2)}           # a real answer
    assert follow_up_state(job, [ack], now=NOW)["due"] is True
    assert follow_up_state(job, [ack, reply], now=NOW)["reason"] == "replied"
    assert follow_up_state({**job, "status": "Interview in progress"}, [], now=NOW)["reason"] == "not_waiting"
    assert follow_up_state({**job, "follow_up_muted": True}, [], now=NOW)["reason"] == "muted"
    two = {**job, "follow_ups": [{"at": _ago(9)}, {"at": _ago(8)}]}
    assert follow_up_state(two, [], now=NOW)["reason"] == "max_reached"


def test_clock_restarts_after_a_follow_up():
    job = {"status": "Applied", "applied_at": _ago(20), "follow_ups": [{"at": _ago(3)}]}
    s = follow_up_state(job, [], now=NOW)
    assert not s["due"] and s["count"] == 1 and s["days_since"] == 3
    job["follow_ups"] = [{"at": _ago(8)}]
    assert follow_up_state(job, [], now=NOW)["due"] is True


def test_parse_email_splits_subject():
    subject, body = parse_email("Here is your email:\nSubject: **Checking in**\n\n\n\nDear Hiring Manager,\nHi.", "Default")
    assert subject == "Checking in" and body == "Dear Hiring Manager,\nHi."
    assert parse_email("Dear Hiring Manager,\nHi.", "Default") == ("Default", "Dear Hiring Manager,\nHi.")


# ---- API -----------------------------------------------------------------------------
_job_count = 0


def _applied_job(days_ago: int) -> dict:
    """Full flow (resume -> posting -> tailor -> apply), then move the applied date back.

    Each call uses its own job title: /api/apply returns the existing tracker job for
    the same company + title (no duplicate 'Applied' rows), and these tests need new jobs.
    """
    global _job_count
    _job_count += 1
    text = POSTING.replace(
        "Job Title: Junior Full Stack Developer",
        f"Job Title: Junior Full Stack Developer (follow-up test {_job_count})",
        1,
    )
    resume = client.post("/api/resumes/text", json={"name": "FU resume", "text": RESUME}).json()
    posting = client.post("/api/postings/text", json={"text": text}).json()
    tailored = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    job = client.post("/api/apply", json={"tailored_id": tailored["id"]}).json()["job"]
    get_store().update(JOBS, job["id"], {"applied_at": _days_ago(days_ago)})
    return job


def test_reminder_draft_send_and_mute_flow():
    job = _applied_job(9)
    fresh = _applied_job(2)

    listed = client.get("/api/tracker/jobs").json()
    by_id = {j["id"]: j for j in listed["jobs"]}
    assert by_id[job["id"]]["follow_up"]["due"] is True
    assert by_id[fresh["id"]]["follow_up"]["reason"] == "waiting"
    assert listed["follow_ups_due"] >= 1
    assert job["id"] in [j["id"] for j in client.get("/api/tracker/follow-ups").json()]
    assert client.get(f"/api/tracker/jobs/{job['id']}").json()["follow_up"]["due"] is True

    # Draft (offline template): real facts only, signed with the resume's name
    d = client.post(f"/api/tracker/jobs/{job['id']}/follow-up/draft", json={}).json()
    assert d["llm"]["provider"] == "stub" and "Junior Full Stack Developer" in d["subject"]
    assert d["body"].startswith("Dear Hiring Manager,") and "Maple Software" in d["body"]
    assert "Alex Martin" in d["body"] and d["check_skills"] == [] and d["check_numbers"] == []
    stored = client.get(f"/api/tracker/jobs/{job['id']}").json()["follow_up_draft"]
    assert stored["subject"] == d["subject"]

    e = client.put(f"/api/tracker/jobs/{job['id']}/follow-up/draft",
                   json={"subject": "Checking in", "body": d["body"] + "\nP.S. Edited."}).json()
    assert e["edited"] and e["subject"] == "Checking in"

    # Sent -> recorded, no longer due, draft cleared
    r = client.post(f"/api/tracker/jobs/{job['id']}/follow-up/sent").json()
    assert r["follow_up"]["due"] is False and r["follow_up"]["count"] == 1
    assert r["follow_ups"][0]["subject"] == "Checking in" and r["follow_up_draft"] is None
    assert job["id"] not in [j["id"] for j in client.get("/api/tracker/follow-ups").json()]

    # Mute / unmute
    old = _applied_job(12)
    assert client.put(f"/api/tracker/jobs/{old['id']}/follow-up/mute", json={"muted": True}).json()["follow_up"]["reason"] == "muted"
    assert client.put(f"/api/tracker/jobs/{old['id']}/follow-up/mute", json={"muted": False}).json()["follow_up"]["due"] is True


def test_only_applied_jobs_can_be_marked_followed_up():
    job = _applied_job(9)
    client.patch(f"/api/tracker/jobs/{job['id']}", json={"status": "Rejected"})
    assert client.post(f"/api/tracker/jobs/{job['id']}/follow-up/sent").status_code == 400
    assert client.post("/api/tracker/jobs/nope/follow-up/sent").status_code == 404
