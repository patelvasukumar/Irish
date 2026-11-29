"""
C7 - Follow-up reminders: which applications need a follow-up, the follow-up
email draft (C2), and recording that it was sent.
"""
from __future__ import annotations

from datetime import datetime, timezone

from backend.job_tracker.independent.followup_rules import follow_up_state, parse_time
from backend.profile.dependent.profile_service import get_profile, profile_resume_text
from backend.storage.dependent.store import EMAILS, JOBS, POSTINGS, RESUMES, TAILORED, get_store
from backend.text_generation.dependent.followup_writer import write_follow_up
from backend.text_generation.independent.cover_letter_prompts import number_keys
from backend.text_recognition.independent.skill_extractor import extract_skills, normalize_text, split_sections
from configuration.settings import settings


class FollowUpError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _job(job_id: str) -> dict:
    job = get_store().get(JOBS, job_id)
    if not job:
        raise FollowUpError("job not found", 404)
    return job


def _emails_by_job() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for e in get_store().all(EMAILS):
        out.setdefault(e.get("job_id"), []).append(e)
    return out


def state(job: dict, emails: list[dict] | None = None) -> dict:
    if emails is None:
        emails = get_store().all(EMAILS, where=lambda e: e.get("job_id") == job["id"])
    return follow_up_state(job, emails, after_days=settings.follow_up_after_days,
                           max_follow_ups=settings.follow_up_max)


def with_follow_up(jobs: list[dict]) -> list[dict]:
    """Copies of the jobs with their `follow_up` state."""
    emails = _emails_by_job()
    return [{**j, "follow_up": state(j, emails.get(j["id"], []))} for j in jobs]


def due() -> list[dict]:
    """Applications that need a follow-up now, waiting longest first."""
    jobs = [j for j in with_follow_up(get_store().all(JOBS)) if j["follow_up"]["due"]]
    return sorted(jobs, key=lambda j: j["follow_up"]["days_since"], reverse=True)


# ---- the email ------------------------------------------------------------------
def _context(job: dict) -> dict:
    """Facts for the email: the ORIGINAL resume (or profile) and the posting."""
    store = get_store()
    tailored = store.get(TAILORED, job["resume_id"]) if job.get("resume_id") else None
    resume = store.get(RESUMES, tailored["resume_id"]) if tailored and tailored.get("resume_id") else None
    posting_id = job.get("posting_id") or (tailored or {}).get("posting_id")
    posting = store.get(POSTINGS, posting_id) if posting_id else None

    resume_text, name, contact = "", "", ""
    if resume:
        resume_text = resume.get("text", "")
    else:
        try:
            resume_text = profile_resume_text()
        except ValueError:
            resume_text = ""
    if resume_text:
        header = [l.strip().lstrip("# ").strip()
                  for l in split_sections(normalize_text(resume_text)).get("header", "").splitlines() if l.strip()]
        name = header[0] if header else ""
        contact = " | ".join(header[1:2])
    if not name:
        p = get_profile()
        name = p.get("full_name") or "Your Name"
        contact = " | ".join(x for x in (p.get("email"), p.get("phone")) if x)
    return {"resume_text": resume_text, "posting_text": (posting or {}).get("text", ""), "name": name, "contact": contact}


def write_draft(job_id: str, instructions: str = "", provider: str | None = None) -> dict:
    job = _job(job_id)
    st = state(job)
    ctx = _context(job)
    applied = parse_time(job.get("applied_at")) or datetime.now(timezone.utc)
    result = write_follow_up(
        title=job.get("title") or "the position", company=job.get("company") or "",
        applied_on=applied.strftime("%B %d, %Y").replace(" 0", " "), days_since=st["days_since"],
        name=ctx["name"], contact=ctx["contact"], resume_text=ctx["resume_text"], posting_text=ctx["posting_text"],
        follow_up_number=st["count"] + 1, extra_instructions=instructions, provider=provider,
    )
    draft = {**result, "created_at": _now(), "edited": False}
    get_store().update(JOBS, job_id, {"follow_up_draft": {k: v for k, v in draft.items() if k != "warning"}})
    return draft


def save_draft(job_id: str, subject: str, body: str) -> dict:
    job = _job(job_id)
    old = job.get("follow_up_draft") or {}
    text = f"{subject}\n{body}"
    draft = {
        **old, "subject": subject, "body": body, "edited": True,
        # Keep only the warnings for lines that are still there after the edit.
        "check_skills": [s for s in old.get("check_skills", []) if s in extract_skills(text)],
        "check_numbers": [n for n in old.get("check_numbers", []) if n in number_keys(text)],
    }
    get_store().update(JOBS, job_id, {"follow_up_draft": draft})
    return draft


def mark_sent(job_id: str) -> dict:
    job = _job(job_id)
    if job.get("status") != "Applied":
        raise FollowUpError("Follow-ups are only for applications that are still 'Applied'.")
    draft = job.get("follow_up_draft") or {}
    sent = (job.get("follow_ups") or []) + [{"at": _now(), "subject": draft.get("subject")}]
    row = get_store().update(JOBS, job_id, {"follow_ups": sent, "follow_up_draft": None})
    return {**row, "follow_up": state(row)}


def set_muted(job_id: str, muted: bool) -> dict:
    _job(job_id)
    row = get_store().update(JOBS, job_id, {"follow_up_muted": muted})
    return {**row, "follow_up": state(row)}
