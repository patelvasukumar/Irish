"""
C7 - Follow-up reminder rules (pure functions).

A job needs a follow-up when it is still "Applied", nobody from the company
has replied, and enough days have passed since you applied (or since your
last follow-up). An automatic "we received your application" email does not
count as a reply.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

WAITING_STATUS = "Applied"


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def is_reply(email: dict) -> bool:
    """A real answer from the company (an acknowledgement is detected as 'Applied')."""
    return email.get("detected_status") != WAITING_STATUS


def follow_up_state(
    job: dict,
    emails: list[dict],
    now: datetime | None = None,
    after_days: int = 7,
    max_follow_ups: int = 2,
) -> dict:
    """Everything the screens need: is it due, why (not), and when."""
    now = now or datetime.now(timezone.utc)
    sent = job.get("follow_ups") or []
    applied = parse_time(job.get("applied_at")) or parse_time(job.get("created_at")) or now
    last_sent = parse_time(sent[-1]["at"]) if sent else None
    last_contact = max(d for d in (applied, last_sent) if d)
    replies = [e for e in emails if is_reply(e) and (parse_time(e.get("received_at")) or now) >= applied]

    base = {
        "due": False,
        "count": len(sent),
        "max": max_follow_ups,
        "last_follow_up_at": sent[-1]["at"] if sent else None,
        "days_since": max(0, (now - last_contact).days),
        "due_at": (last_contact + timedelta(days=after_days)).isoformat(),
        "muted": bool(job.get("follow_up_muted")),
    }
    if job.get("status") != WAITING_STATUS:
        return {**base, "reason": "not_waiting", "due_at": None}
    if replies:
        return {**base, "reason": "replied", "due_at": None}
    if base["muted"]:
        return {**base, "reason": "muted", "due_at": None}
    if len(sent) >= max_follow_ups:
        return {**base, "reason": "max_reached", "due_at": None}
    if now - last_contact >= timedelta(days=after_days):
        return {**base, "due": True, "reason": "due"}
    return {**base, "reason": "waiting"}
