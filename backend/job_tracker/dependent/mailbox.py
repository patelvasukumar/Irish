"""
C7 - Read-only mailbox reader (IMAP).

Reads only headers (subject, sender, date) and a short snippet of new emails
and passes them to the tracker. The mailbox is opened READ-ONLY, so nothing
is marked as read, moved or deleted. Use an app password (e.g. Gmail).

Only the subject, sender, time and a link to open the email are saved - the
email body is used for deciding the status and then dropped (risk R9).

When MAILBOX_CHECK_MINUTES is above 0 and the mailbox is set up in .env, the
agent also checks the mailbox by itself on that schedule while the backend runs.
"""
from __future__ import annotations

import asyncio
import email
import imaplib
import logging
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from backend.job_tracker.dependent.tracker_service import get_state, ingest_email
from backend.job_tracker.independent.email_classifier import email_link
from backend.storage.dependent.store import get_store
from configuration.settings import settings

log = logging.getLogger("irish.mailbox")
MAILBOX_STATE = "mailbox_state"
SNIPPET_CHARS = 1500  # enough for the status sentence; never saved


def _decode(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def _part_text(part: email.message.Message) -> str:
    payload = part.get_payload(decode=True) or b""
    return payload.decode(part.get_content_charset() or "utf-8", errors="ignore")


def _snippet(msg: email.message.Message, limit: int = SNIPPET_CHARS) -> str:
    """Plain text of the email; HTML-only emails (Workday, Greenhouse) are turned into text."""
    html = ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() == "text/plain":
            text = _part_text(part).strip()
            if text:
                return " ".join(text.split())[:limit]
        elif part.get_content_type() == "text/html" and not html:
            html = _part_text(part)
    if html:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["style", "script", "head"]):
            tag.decompose()
        return " ".join(soup.get_text(" ").split())[:limit]
    return ""


def is_configured() -> bool:
    return bool(settings.imap_user and settings.imap_password)


def mailbox_state() -> dict:
    """When the mailbox was last checked and what was found (shown in the tracker)."""
    row = get_store().get_singleton(MAILBOX_STATE) or {}
    return {
        "configured": is_configured(),
        "auto_check_minutes": settings.mailbox_check_minutes if is_configured() else 0,
        "last_checked_at": row.get("last_checked_at"),
        "last_result": row.get("last_result"),
        "last_error": row.get("last_error"),
    }


def _remember(result: dict | None = None, error: str | None = None) -> None:
    get_store().set_singleton(MAILBOX_STATE, {
        "last_checked_at": datetime.now(timezone.utc).isoformat(),
        "last_result": {k: result[k] for k in ("checked", "job_emails")} if result else None,
        "last_error": error,
    })


def check_mailbox(days: int = 14, limit: int = 100) -> dict:
    if not is_configured():
        raise RuntimeError("Mailbox not configured. Set IMAP_HOST, IMAP_USER and IMAP_PASSWORD in .env.")
    since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
    results = []
    llm_budget = settings.email_llm_max_per_check
    try:
        with imaplib.IMAP4_SSL(settings.imap_host) as imap:
            imap.login(settings.imap_user, settings.imap_password)
            imap.select(settings.imap_folder, readonly=True)
            _, data = imap.search(None, f'(SINCE "{since}")')
            ids = data[0].split()[-limit:]
            for num in ids:
                _, msg_data = imap.fetch(num, "(BODY.PEEK[])")
                msg = email.message_from_bytes(msg_data[0][1])
                try:
                    received = parsedate_to_datetime(msg.get("Date")).isoformat()
                except (TypeError, ValueError):
                    received = None
                message_id = msg.get("Message-ID")
                res = ingest_email(
                    subject=_decode(msg.get("Subject")),
                    sender=_decode(msg.get("From")),
                    snippet=_snippet(msg),
                    received_at=received,
                    link=email_link(settings.imap_host, message_id),
                    message_id=message_id,
                    use_llm=llm_budget > 0,
                )
                if res.get("llm_tried"):
                    llm_budget -= 1
                if res.get("is_job") and not res.get("skipped"):
                    results.append(res)
    except Exception as exc:
        _remember(error=str(exc))
        raise
    out = {"checked": len(ids), "job_emails": len(results), "results": results}
    _remember(out)
    return out


async def auto_check_loop() -> None:
    """Check the mailbox every MAILBOX_CHECK_MINUTES while the backend runs (stops with the app)."""
    minutes = settings.mailbox_check_minutes
    if minutes <= 0 or not is_configured():
        return
    log.info("Mailbox auto-check every %s minutes.", minutes)
    while True:
        if get_state().get("enabled", True):
            try:
                found = await asyncio.to_thread(check_mailbox, 3)
                log.info("Mailbox checked: %s emails, %s about jobs.", found["checked"], found["job_emails"])
            except Exception as exc:  # noqa: BLE001 - keep the loop alive on network errors
                log.warning("Mailbox check failed: %s", exc)
        await asyncio.sleep(minutes * 60)
