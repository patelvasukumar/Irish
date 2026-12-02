"""
C9 - Apply agent service: starts one apply session per application on its
own thread, passes the user's answers to it, and keeps the "Saved answers"
list (answers the user chose to reuse on the next application).

Only one session runs at a time, because every session uses the same
browser profile (data/browser_profile/). Starting a new one stops the old one.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import threading
from pathlib import Path

from backend.applications.dependent.application_service import open_portal, submit_application
from backend.applications.independent.application_rules import SUBMITTED as APP_SUBMITTED, ApplicationError
from backend.apply_agent.dependent.agent import AgentContext, ApplyAgent, ApplySession
from backend.apply_agent.dependent.browser import INSTALL_HELP, BrowserDriver, playwright_installed
from backend.apply_agent.independent.answer_prompts import ANSWER_SYSTEM, build_answer_prompt, parse_answer
from backend.apply_agent.independent.field_rules import profile_values, question_key
from backend.apply_agent.independent.session_rules import DONE_STATES, CommandError, tracker_note
from backend.apply_agent.independent.site_rules import detect_site
from backend.credential_manager.dependent.credential_service import get_login_for_automation
from backend.profile.dependent.profile_service import get_profile
from backend.storage.dependent.store import (
    APPLICATIONS,
    APPLY_ANSWERS,
    COVER_LETTERS,
    JOBS,
    POSTINGS,
    TAILORED,
    get_store,
)
from configuration.local_save import safe_name, save_resume
from configuration.settings import settings

log = logging.getLogger(__name__)

_SESSIONS: dict[str, ApplySession] = {}
_THREADS: dict[str, threading.Thread] = {}
_LOCK = threading.Lock()


def make_driver() -> BrowserDriver:
    """The real browser. Tests replace this with a fake driver."""
    return BrowserDriver(
        headless=settings.apply_browser_headless,
        channel=settings.apply_browser_channel,
        profile_dir=settings.apply_browser_profile_dir,
        timeout_seconds=settings.apply_step_timeout_seconds,
    )


def status() -> dict:
    ok = playwright_installed()
    return {
        "available": ok,
        "message": "Ready: Irish opens the job site in a browser window on this computer." if ok else INSTALL_HELP,
        "browser": settings.apply_browser_channel,
        "headless": settings.apply_browser_headless,
    }


# ---- saved answers ----------------------------------------------------------------
def list_answers() -> list[dict]:
    rows = get_store().all(APPLY_ANSWERS)
    rows.sort(key=lambda r: (r.get("question") or "").lower())
    return rows


def saved_answer_map() -> dict[str, str]:
    return {r["key"]: r["answer"] for r in get_store().all(APPLY_ANSWERS) if r.get("key") and r.get("answer")}


def save_answer(question: str, key: str | None, answer: str, sensitive: bool = False) -> dict:
    store = get_store()
    key = key or question_key(question)
    existing = store.all(APPLY_ANSWERS, where=lambda r: r.get("key") == key)
    if existing:
        return store.update(APPLY_ANSWERS, existing[0]["id"], {"answer": answer, "question": question})
    return store.insert(APPLY_ANSWERS, {"question": question, "key": key, "answer": answer, "sensitive": sensitive})


def update_answer(answer_id: str, answer: str) -> dict | None:
    return get_store().update(APPLY_ANSWERS, answer_id, {"answer": answer})


def delete_answer(answer_id: str) -> bool:
    return get_store().delete(APPLY_ANSWERS, answer_id)


# ---- what the agent needs ---------------------------------------------------------------
def _ai_answer(question: str, resume_text: str, posting_text: str, letter: str,
               title: str | None, company: str | None) -> str | None:
    from backend.text_generation.dependent.llm_factory import get_llm
    from backend.text_generation.independent.llm_providers import StubProvider

    llm = get_llm()
    if isinstance(llm, StubProvider):  # the offline writer cannot answer questions honestly
        return None
    try:
        raw = llm.generate(ANSWER_SYSTEM, build_answer_prompt(question, resume_text, posting_text, letter, title, company))
    except Exception as exc:  # noqa: BLE001 - then the user is asked instead
        log.info("AI answer failed: %s", exc)
        return None
    return parse_answer(raw)


def _file_base(profile: dict) -> str:
    return safe_name(profile.get("full_name") or "", "My")


def _build_context(app: dict, tailored: dict, posting: dict, letter: dict | None, profile: dict) -> AgentContext:
    app_id = app["id"]
    company = app.get("company") or tailored.get("company") or posting.get("company")
    title = app.get("title") or tailored.get("title") or posting.get("title")
    folder = company or "unknown_company"
    base = _file_base(profile)

    def login() -> dict | None:
        cred_id = (get_store().get(APPLICATIONS, app_id) or {}).get("credential_id")
        if not cred_id:
            return None
        try:
            return get_login_for_automation(cred_id)
        except (KeyError, PermissionError):
            return None

    def resume_file() -> Path:
        latest = get_store().get(TAILORED, tailored["id"]) or tailored  # with the user's last edits
        return save_resume(folder, f"{base}_Resume", latest["text"], "pdf")

    def letter_text() -> str:
        if not letter:
            return ""
        latest = get_store().get(COVER_LETTERS, letter["id"]) or letter
        return latest.get("text") or ""

    def letter_file() -> Path | None:
        text = letter_text()
        return save_resume(folder, f"{base}_Cover_Letter", text, "pdf") if text else None

    def ai_answer(question: str) -> str | None:
        latest = get_store().get(TAILORED, tailored["id"]) or tailored
        return _ai_answer(question, latest.get("text") or "", posting.get("text") or "", letter_text(), title, company)

    def mark_submitted(filled: list[dict], site: str) -> dict:
        store = get_store()
        try:
            job = submit_application(app_id)["job"]
        except ApplicationError:
            current = store.get(APPLICATIONS, app_id) or {}
            if current.get("status") != APP_SUBMITTED or not current.get("job_id"):
                raise
            job = store.get(JOBS, current["job_id"]) or {}
        if job.get("id"):
            note = tracker_note(filled, site)
            old = (job.get("notes") or "").strip()
            job = store.update(JOBS, job["id"], {"notes": f"{old}\n\n{note}" if old else note}) or job
        store.update(APPLICATIONS, app_id, {"applied_by_agent": True})
        return job

    def save_log(filled: list[dict]) -> None:
        if get_store().get(APPLICATIONS, app_id):
            get_store().update(APPLICATIONS, app_id, {"apply_log": filled})

    return AgentContext(
        url=app["url"], site=detect_site(app["url"]), company=company, title=title,
        profile_values=profile_values(profile), saved_answers=saved_answer_map(),
        has_cover_letter=bool(letter and letter.get("text")),
        login=login, resume_file=resume_file, cover_letter_file=letter_file, cover_letter_text=letter_text,
        ai_answer=ai_answer, save_answer=save_answer, mark_submitted=mark_submitted, save_log=save_log,
        wait_seconds=settings.apply_wait_minutes * 60, keep_open_seconds=settings.apply_keep_open_minutes * 60,
        max_pages=settings.apply_max_pages,
    )


def _run(agent: ApplyAgent) -> None:
    # Windows: Playwright starts the browser as a subprocess, which needs the Proactor loop.
    loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(agent.run())
    finally:
        loop.close()


# ---- sessions ------------------------------------------------------------------------------
def _stop_all(wait_seconds: float = 15.0) -> None:
    """Stop every running session and close its browser (they share one browser profile)."""
    with _LOCK:
        sessions = list(_SESSIONS.values())
        threads = list(_THREADS.values())
    for s in sessions:
        s.request_close()
    for t in threads:
        if t.is_alive():
            t.join(timeout=wait_seconds)


def start(app_id: str, credential_id: str | None = None) -> dict:
    """'Open job portal to apply': open the site and start filling the application."""
    if make_driver is _DEFAULT_DRIVER and not playwright_installed():
        raise ApplicationError(INSTALL_HELP, 503)
    store = get_store()
    app = store.get(APPLICATIONS, app_id)
    if not app:
        raise ApplicationError("application not found", 404)
    if not app.get("url"):
        raise ApplicationError(
            "This job posting has no link, so the apply agent cannot open it. Apply on the company's site by hand."
        )
    # Same checks as opening the portal by hand (tailored resume, login permission),
    # and the card shows "Waiting to submit" from now on.
    open_portal(app_id, credential_id)
    app = store.get(APPLICATIONS, app_id)
    tailored = store.get(TAILORED, app["tailored_id"])
    posting = store.get(POSTINGS, app["posting_id"]) if app.get("posting_id") else {}
    letter = store.get(COVER_LETTERS, app["cover_letter_id"]) if app.get("cover_letter_id") else None
    ctx = _build_context(app, tailored, posting or {}, letter, get_profile())

    session = ApplySession(app_id, url=app["url"], site=ctx.site, company=ctx.company, title=ctx.title)
    _stop_all()
    forget_finished()
    agent = ApplyAgent(session, make_driver(), ctx)
    thread = threading.Thread(target=_run, args=(agent,), name=f"apply-agent-{session.id[:6]}", daemon=True)
    with _LOCK:
        _SESSIONS[session.id] = session
        _THREADS[session.id] = thread
    thread.start()
    return session.snapshot()


def get(session_id: str) -> dict:
    with _LOCK:
        session = _SESSIONS.get(session_id)
    if not session:
        raise ApplicationError("apply session not found", 404)
    return session.snapshot()


def latest_for_application(app_id: str) -> dict | None:
    with _LOCK:
        sessions = [s.snapshot() for s in _SESSIONS.values()]
    mine = [s for s in sessions if s["application_id"] == app_id]
    mine.sort(key=lambda s: s["started_at"])
    return mine[-1] if mine else None


def command(session_id: str, name: str, payload: dict | None = None) -> dict:
    with _LOCK:
        session = _SESSIONS.get(session_id)
    if not session:
        raise ApplicationError("apply session not found", 404)
    try:
        session.send(name, payload or {})
    except CommandError as exc:
        raise ApplicationError(str(exc), 409) from exc
    return session.snapshot()


def shutdown() -> None:
    """Backend is stopping: stop every session and close its browser."""
    _stop_all(wait_seconds=5.0)


def forget_finished() -> None:
    """Drop finished sessions whose thread has ended (keeps memory small)."""
    with _LOCK:
        for sid in [sid for sid, s in _SESSIONS.items()
                    if s.state in DONE_STATES and not _THREADS[sid].is_alive()]:
            _SESSIONS.pop(sid, None)
            _THREADS.pop(sid, None)


_DEFAULT_DRIVER = make_driver
