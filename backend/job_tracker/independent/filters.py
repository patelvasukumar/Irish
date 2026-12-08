"""C7 - Tracker list filtering (pure functions)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.job_tracker.independent.email_classifier import JobStatus
from backend.text_recognition.independent.skill_extractor import strip_accents, normalize_city, normalize_province


def _key(value: str | None) -> str:
    """'Montréal ' and 'montreal' compare equal (case, spaces and accents ignored)."""
    return " ".join(strip_accents(value or "").lower().split())


def _same(a: str | None, b: str | None) -> bool:
    return _key(a) == _key(b)


def _city(value: str | None) -> str:
    """'Montréal' and 'Montreal' are one city (jobs saved before the fix may hold either)."""
    return normalize_city(value) or ""


def _province(value: str | None) -> str:
    """'ON', 'on' and 'Ontario' are the same province (jobs saved before the fix may hold 'ON')."""
    return normalize_province(value) or ""


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def filter_jobs(
    jobs: list[dict],
    days: int | None = None,
    company: str | None = None,
    city: str | None = None,
    province: str | None = None,
    status: str | None = None,
    search: str | None = None,
) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    out = []
    for job in jobs:
        applied = _parse(job.get("applied_at") or job.get("created_at"))
        if since and (applied is None or applied < since):
            continue
        if company and not _same(job.get("company"), company):
            continue
        if city and not _same(_city(job.get("city")), _city(city)):
            continue
        if province and not _same(_province(job.get("province")), _province(province)):
            continue
        if status and job.get("status") != status:
            continue
        if search and _key(search) not in _key(f"{job.get('title') or ''} {job.get('company') or ''}"):
            continue
        out.append(job)
    out.sort(key=lambda j: j.get("applied_at") or j.get("created_at") or "", reverse=True)
    return out


def filter_options(jobs: list[dict]) -> dict:
    """Only values that exist in the list (Ottawa appears only if a job is in Ottawa)."""
    def distinct(key: str, clean=lambda v: v.strip()) -> list[str]:
        # One entry per value, ignoring case and spaces ("Ottawa" = "ottawa ");
        # the first spelling seen is shown.
        seen: dict[str, str] = {}
        for j in jobs:
            value = clean(j.get(key) or "")
            if value:
                seen.setdefault(_key(value), value)
        return sorted(seen.values(), key=str.lower)

    return {
        "companies": distinct("company"),
        "cities": distinct("city", _city),
        "provinces": distinct("province", _province),
        "statuses": distinct("status"),
    }


def status_counts(jobs: list[dict]) -> dict[str, int]:
    """How many jobs have each of the four statuses (0 when none), in the usual order."""
    counts = {s.value: 0 for s in JobStatus}
    for job in jobs:
        if job.get("status") in counts:
            counts[job["status"]] += 1
    return counts
