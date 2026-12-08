"""
C7 - Job Application Tracker service (single user, Canada only).
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone

from backend.job_tracker.dependent.email_sorter import sort_email  # C7 + C2
from backend.job_tracker.independent.email_classifier import (
    JobStatus,
    guess_company_from_sender,
    same_company,
    should_auto_update,
    title_from_subject,
)
from backend.job_tracker.independent.filters import filter_jobs, filter_options, status_counts
from backend.storage.dependent.store import EMAILS, JOBS, get_store
from backend.text_recognition.independent.skill_extractor import normalize_province

TRACKER_STATE = "tracker_state"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---- tracker on/off ------------------------------------------------------
def get_state() -> dict:
    return get_store().get_singleton(TRACKER_STATE) or {"id": TRACKER_STATE, "enabled": True}


def set_enabled(enabled: bool) -> dict:
    return get_store().set_singleton(TRACKER_STATE, {"enabled": enabled})


# ---- jobs ----------------------------------------------------------------
def _clean(value) -> str | None:
    """Spaces around a typed value removed; an empty value is None."""
    if not isinstance(value, str):
        return value
    return " ".join(value.split()) or None


def add_job(data: dict) -> dict:
    row = {
        "title": _clean(data.get("title")) or "Untitled role",
        # No placeholder text: the tracker shows nothing for an unknown company.
        "company": _clean(data.get("company")),
        "city": _clean(data.get("city")),
        # Full name ("Ontario", not "ON"), the same as the profile form, so the
        # province filter does not show the same province twice.
        "province": normalize_province(data.get("province")),
        "country": "Canada",
        "url": data.get("url"),
        "status": data.get("status") or JobStatus.APPLIED.value,
        "applied_at": data.get("applied_at") or _now(),
        "notes": data.get("notes", ""),
        "resume_id": data.get("resume_id"),
        "posting_id": data.get("posting_id"),
        "status_history": [{"status": data.get("status") or JobStatus.APPLIED.value, "at": _now(), "by": "user"}],
    }
    return get_store().insert(JOBS, row)


def find_job_for_posting(posting_id: str | None, url: str | None, company: str | None, title: str | None) -> dict | None:
    """The tracker job already made for the same posting, if any (prevents duplicate 'Applied' rows)."""
    jobs = get_store().all(JOBS)
    for job in jobs:
        if posting_id and job.get("posting_id") == posting_id:
            return job
        if url and job.get("url") and job["url"] == url:
            return job
    if company and title:
        for job in jobs:
            if (job.get("company") or "").lower() == company.lower() and (job.get("title") or "").lower() == title.lower():
                return job
    return None


def list_jobs(**filters) -> dict:
    from backend.job_tracker.dependent.followup_service import with_follow_up

    jobs = with_follow_up(get_store().all(JOBS))
    return {
        "jobs": filter_jobs(jobs, **filters), "filters": filter_options(jobs), "state": get_state(),
        # Counted over all jobs, so the reminder shows even when a filter hides them.
        "follow_ups_due": sum(1 for j in jobs if j["follow_up"]["due"]),
        # Status summary row at the top of the Tracker (also over all jobs).
        "status_counts": status_counts(jobs),
    }


def get_job(job_id: str) -> dict | None:
    job = get_store().get(JOBS, job_id)
    if job:
        from backend.job_tracker.dependent.followup_service import state as follow_up_state

        job["emails"] = sorted(
            get_store().all(EMAILS, where=lambda e: e.get("job_id") == job_id),
            key=lambda e: e.get("received_at", ""),
        )
        job["follow_up"] = follow_up_state(job, job["emails"])
    return job


def update_job(job_id: str, changes: dict, by: str = "user") -> dict | None:
    store = get_store()
    job = store.get(JOBS, job_id)
    if not job:
        return None
    changes = {k: v for k, v in changes.items() if v is not None}
    for key in ("title", "company", "city", "province", "url"):
        if key in changes:
            changes[key] = _clean(changes[key])
    if "title" in changes and not changes["title"]:
        changes["title"] = "Untitled role"
    if "province" in changes:
        changes["province"] = normalize_province(changes["province"])
    if "status" in changes and changes["status"] != job.get("status"):
        history = job.get("status_history", []) + [{"status": changes["status"], "at": _now(), "by": by}]
        changes["status_history"] = history
    updated = store.update(JOBS, job_id, changes)
    if updated and updated.get("status") == JobStatus.SUCCESSFUL.value:
        updated["prompt_success_options"] = ["delete_history", "save_zip", "stop_tracker"]
    return updated


def delete_job(job_id: str) -> bool:
    store = get_store()
    for email in store.all(EMAILS, where=lambda e: e.get("job_id") == job_id):
        store.delete(EMAILS, email["id"])
    return store.delete(JOBS, job_id)


# ---- emails (C7 agent) ---------------------------------------------------
_CLOSED = {JobStatus.REJECTED.value, JobStatus.SUCCESSFUL.value}


def _named_in(name: str | None, text: str) -> bool:
    """The whole name appears in the text: a company "B" or a job "Dev" must not match "about" or "developer"."""
    name = (name or "").strip().lower()
    return len(name) >= 2 and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text) is not None


def _title_in(job: dict, text: str, title: str | None) -> bool:
    job_title = (job.get("title") or "").lower()
    if not job_title:
        return False
    if _named_in(job_title, text):
        return True
    t = (title or "").lower()
    return bool(t) and (t in job_title or job_title in t)


def _newest_open(jobs: list[dict]) -> dict:
    """The application the email most likely answers: the newest one that is still open."""
    open_jobs = [j for j in jobs if j.get("status") not in _CLOSED] or jobs
    return max(open_jobs, key=lambda j: j.get("applied_at") or "")


def _match_job(company: str | None, subject: str, snippet: str = "", title: str | None = None) -> dict | None:
    """Which tracker job an email is about (risk R8: the user can relink it by hand)."""
    jobs = get_store().all(JOBS)
    text = f"{subject}\n{snippet}".lower()
    if company:
        same = [j for j in jobs if same_company(j.get("company"), company)]
        if same:
            titled = [j for j in same if _title_in(j, text, title)]
            return _newest_open(titled or same)
    # No company from the sender: the company or the job title named in the email.
    named = [j for j in jobs if _named_in(j.get("company"), text)]
    if named:
        titled = [j for j in named if _title_in(j, text, title)]
        return _newest_open(titled or named)
    if title:
        titled = [j for j in jobs if _title_in(j, text, title)]
        if len(titled) == 1:
            return titled[0]
    return None


def ingest_email(subject: str, sender: str, snippet: str = "", received_at: str | None = None,
                 link: str | None = None, message_id: str | None = None, use_llm: bool = True) -> dict:
    """Classify one email (rules + LLM when unsure); link it to a job (create the job if needed); update status."""
    if not get_state().get("enabled", True):
        return {"is_job": False, "skipped": "tracker is stopped"}
    store = get_store()
    if message_id and store.all(EMAILS, where=lambda e: e.get("message_id") == message_id):
        return {"is_job": True, "skipped": "already processed"}

    result = sort_email(subject, sender, snippet, use_llm=use_llm)
    if not result["is_job"]:
        return {**result, "status": None}

    company = guess_company_from_sender(sender, subject)
    title = title_from_subject(subject)
    job = _match_job(company, subject, snippet, title)
    created = False
    if job is None and result["status"] is None and result.get("classified_by", "rules") == "rules":
        # Only a hint of a job (recruiter mail, "your application was viewed") and no AI model
        # to confirm it: no new tracker row for it. It still joins a job that is already there.
        return {**result, "is_job": False, "status": None,
                "skipped": "not sure it is about one of your applications - no job added"}
    if job is None:
        # The agent adds a job it does not know yet (flow step 10).
        job = add_job({"title": title or subject[:120], "company": company,
                       "status": (result["status"] or JobStatus.APPLIED).value})
        get_store().update(JOBS, job["id"], {"source": "email"})
        created = True

    # Only the link, time, subject and sender are saved - never the full body (R9).
    email_row = store.insert(EMAILS, {
        "job_id": job["id"], "subject": subject, "sender": sender,
        # Only a web link opens the email; anything else (javascript:, file:) is not kept.
        "link": link if (link or "").lower().startswith(("https://", "http://")) else None,
        "message_id": message_id, "received_at": received_at or _now(),
        "detected_status": result["status"].value if result["status"] else None,
        "classified_by": result.get("classified_by", "rules"),
    })
    status_changed = False
    if result["status"] and not created and should_auto_update(job.get("status"), result["status"]):
        job = update_job(job["id"], {"status": result["status"].value}, by="agent") or job
        status_changed = True

    return {
        "is_job": True,
        "status": result["status"].value if result["status"] else None,
        "confidence": result["confidence"],
        "reason": result.get("reason"),
        "classified_by": result.get("classified_by", "rules"),
        "llm_tried": result.get("llm_tried", False),
        "job_id": job["id"],
        "job_created": created,
        "status_changed": status_changed,
        "email_id": email_row["id"],
        "prompt_success_options": job.get("prompt_success_options"),
    }


def relink_email(email_id: str, job_id: str) -> dict | None:
    """User fixes a wrong link (risk R8)."""
    if not get_store().get(JOBS, job_id):
        return None
    return get_store().update(EMAILS, email_id, {"job_id": job_id})


# ---- success options -----------------------------------------------------
def export_zip() -> bytes:
    store = get_store()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        jobs = store.all(JOBS)
        zf.writestr("jobs.json", json.dumps(jobs, indent=2, ensure_ascii=False))
        zf.writestr("emails.json", json.dumps(store.all(EMAILS), indent=2, ensure_ascii=False))
        lines = ["title,company,city,province,status,applied_at"]
        for j in jobs:
            lines.append(",".join('"' + str(j.get(k) or "").replace('"', "'") + '"'
                                  for k in ["title", "company", "city", "province", "status", "applied_at"]))
        zf.writestr("jobs.csv", "\n".join(lines))
    return buf.getvalue()


def delete_history() -> dict:
    store = get_store()
    return {"jobs_deleted": store.clear(JOBS), "emails_deleted": store.clear(EMAILS)}
