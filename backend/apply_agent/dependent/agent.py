"""
C9 - The apply agent: one application on one job site.

    open the site -> start the application -> sign in (saved login, or the user)
    -> for every page, for every section:
         fill from profile / saved answers / resume -> ask for what is missing
         -> "Is all this correct? Go further?" (the user can change any value)
    -> "Submit this application?" -> submit -> Job Tracker

The agent never submits, accepts terms or creates an account by itself, and
never guesses personal or legal questions. Whatever it cannot do (a CAPTCHA,
a one-time code) it hands to the user in the browser window and waits.

ApplySession is the shared, thread-safe state the API reads and sends
commands to; ApplyAgent runs on its own thread (agent_service.py).
"""
from __future__ import annotations

import asyncio
import copy
import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from backend.apply_agent.independent.field_rules import (
    CHOICE_KINDS,
    display_value,
    group_sections,
    pick_option,
    plan_field,
)
from backend.apply_agent.independent.session_rules import (
    FAILED,
    FILLING,
    NEEDS_USER_ACTION,
    OPENING,
    SIGNING_IN,
    SOURCE_LABELS,
    STARTING,
    STATE_LABELS,
    STOPPED,
    SUBMITTED,
    SUBMITTING,
    WAITING_FOR_ANSWERS,
    WAITING_FOR_REVIEW,
    WAITING_FOR_SUBMIT,
    check_command,
    is_done,
    summary_by_section,
)
from backend.apply_agent.independent.site_rules import (
    looks_submitted,
    nav_buttons,
    sign_in_link,
    start_button,
)

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Stopped(Exception):
    """The session ends without submitting (the browser stays open)."""


# ---- shared state -------------------------------------------------------------
class ApplySession:
    """What the app shows, plus the inbox of the user's commands. Thread-safe."""

    def __init__(self, application_id: str, *, url: str, site: str, company: str | None, title: str | None) -> None:
        self.id = uuid.uuid4().hex
        self._lock = threading.Lock()
        self.inbox: queue.Queue = queue.Queue()
        self.close_requested = threading.Event()
        self._data: dict = {
            "id": self.id, "application_id": application_id,
            "state": STARTING, "state_label": STATE_LABELS[STARTING],
            "message": "Starting the apply agent…",
            "site": site, "url": url, "company": company, "title": title, "browser": None,
            "page": 0, "section": None,
            "questions": [], "review": None, "summary": [], "errors": [],
            "filled": 0, "events": [], "job": None, "browser_open": False,
            "started_at": _now(), "updated_at": _now(), "finished_at": None,
        }

    @property
    def state(self) -> str:
        with self._lock:
            return self._data["state"]

    def snapshot(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def update(self, **changes) -> None:
        with self._lock:
            self._data.update(changes)
            if "state" in changes:
                self._data["state_label"] = STATE_LABELS.get(changes["state"], changes["state"])
                if is_done(changes["state"]) and not self._data.get("finished_at"):
                    self._data["finished_at"] = _now()
            self._data["updated_at"] = _now()

    def event(self, text: str) -> None:
        with self._lock:
            self._data["events"] = (self._data["events"] + [{"at": _now(), "text": text}])[-40:]
            self._data["updated_at"] = _now()

    def send(self, command: str, payload: dict | None = None) -> None:
        """A command from the user (API thread). Raises CommandError if it does not fit the state."""
        with self._lock:
            state = self._data["state"]
            check_command(state, command)
            # Move on at once, so a double click cannot send the same answer twice.
            if command in ("answers", "review", "continue"):
                self._data.update(state=FILLING, state_label=STATE_LABELS[FILLING], message="Continuing…")
            elif command == "submit":
                approve = bool((payload or {}).get("approve"))
                new = SUBMITTING if approve else FILLING
                self._data.update(state=new, state_label=STATE_LABELS[new],
                                  message="Submitting…" if approve else "Not submitting…")
            elif command == "stop":
                self._data["message"] = "Stopping…"
            elif command == "close":
                self._data["message"] = "Closing the browser window…"
                self.close_requested.set()
            self._data["updated_at"] = _now()
        self.inbox.put((command, payload or {}))

    def request_close(self) -> None:
        """Stop now and close the browser (another application is starting, or the backend stops)."""
        self.close_requested.set()
        self.inbox.put(("stop", {}))


# ---- what the agent needs from the rest of the app --------------------------------
@dataclass
class AgentContext:
    url: str
    site: str
    company: str | None
    title: str | None
    profile_values: dict[str, str]
    saved_answers: dict[str, str]
    has_cover_letter: bool
    login: Callable[[], dict | None]                 # {"username", "password"} or None
    resume_file: Callable[[], Path]
    cover_letter_file: Callable[[], Path | None]
    cover_letter_text: Callable[[], str]
    ai_answer: Callable[[str], str | None]
    save_answer: Callable[[str, str, str, bool], None]  # label, key, answer, sensitive
    mark_submitted: Callable[[list[dict], str], dict]    # filled log, site -> job
    save_log: Callable[[list[dict]], None]
    wait_seconds: float = 3600
    keep_open_seconds: float = 7200
    max_pages: int = 20
    poll_seconds: float = 0.3
    extra: dict = field(default_factory=dict)


# ---- the agent -------------------------------------------------------------------
class ApplyAgent:
    def __init__(self, session: ApplySession, driver, ctx: AgentContext) -> None:
        self.s = session
        self.driver = driver
        self.ctx = ctx
        self.saved = dict(ctx.saved_answers)
        self.log: list[dict] = []
        self.done = False
        self.submit_clicked = False
        self.sign_in_tries = 0

    # ---- waiting for the user --------------------------------------------------
    def _check_stop(self) -> None:
        try:
            command, _ = self.s.inbox.get_nowait()
        except queue.Empty:
            return
        if command == "stop":
            raise Stopped(self._stop_message())

    def _stop_message(self) -> str:
        if self.s.close_requested.is_set():
            return "Stopped, and the browser window was closed."
        return "Stopped. The browser window stays open, so you can finish by hand."

    async def _wait(self, *commands: str) -> dict:
        deadline = time.monotonic() + self.ctx.wait_seconds
        while True:
            try:
                command, payload = self.s.inbox.get_nowait()
            except queue.Empty:
                if not await self.driver.is_open():
                    raise Stopped("The browser window was closed, so the apply agent stopped.")
                if time.monotonic() > deadline:
                    minutes = round(self.ctx.wait_seconds / 60)
                    raise Stopped(f"Stopped because there was no answer for {minutes} minutes.")
                await asyncio.sleep(self.ctx.poll_seconds)
                continue
            if command == "stop":
                raise Stopped(self._stop_message())
            if command in commands:
                return payload

    async def _user_action(self, message: str) -> None:
        self.s.update(state=NEEDS_USER_ACTION, message=message)
        self.s.event(message.split(".")[0])
        await self._wait("continue")
        self.s.update(state=FILLING, message="Continuing…")

    # ---- main loop -----------------------------------------------------------
    async def run(self) -> None:
        try:
            self.s.update(state=OPENING, message="Opening the job site in a browser window…")
            await self.driver.start()
            self.s.update(browser_open=True, browser=getattr(self.driver, "browser_name", None))
            await self.driver.goto(self.ctx.url)
            self.s.event(f"Opened {self.ctx.url}")
            await self._pages()
        except Stopped as exc:
            self.s.update(state=STOPPED, message=str(exc), questions=[], review=None)
        except Exception as exc:  # noqa: BLE001 - shown to the user; the browser stays open
            log.exception("apply agent failed")
            name = exc.__class__.__name__
            text = (str(exc).strip().splitlines() or [name])[0][:300]
            browser_missing = name == "BrowserUnavailable"
            self.s.update(
                state=FAILED, questions=[], review=None,
                message=text if browser_missing else
                f"Something went wrong: {text}. The browser window stays open so you can finish by hand.",
            )
        finally:
            try:
                await asyncio.to_thread(self.ctx.save_log, self.log)
            except Exception:  # noqa: BLE001
                log.exception("could not save the apply log")
            await self._keep_open_until_closed()

    async def _keep_open_until_closed(self) -> None:
        """After the end, the browser stays open until the user closes it (or a time limit)."""
        if not await self.driver.is_open():
            self.s.update(browser_open=False)
            await self.driver.close()
            return
        deadline = time.monotonic() + self.ctx.keep_open_seconds
        while (time.monotonic() < deadline and not self.s.close_requested.is_set()
               and await self.driver.is_open()):
            await asyncio.sleep(max(self.ctx.poll_seconds, 0.3))
        await self.driver.close()
        self.s.update(browser_open=False)

    async def _pages(self) -> None:
        last_sig = None
        same = 0
        for page_no in range(1, self.ctx.max_pages + 1):
            self._check_stop()
            self.s.update(state=FILLING, page=page_no, message="Reading the page…", errors=[])
            await self.driver.settle()

            if self.submit_clicked and looks_submitted(await self.driver.page_text()):
                await self._finish_submitted()
                return
            if await self.driver.captcha():
                await self._user_action(
                    "The site shows a CAPTCHA (“I’m not a robot”). Solve it in the browser window, then press Continue."
                )
                continue
            login = await self.driver.login_form()
            if login.get("passwords"):
                await self._sign_in(login)
                continue

            fields, buttons = await self._read_page()
            start = start_button(buttons)
            form_like = any(f.get("required") or f.get("kind") == "file" for f in fields)
            if start and not form_like:
                self.s.event(f"Clicked “{start['text']}”")
                self.s.update(message=f"Clicking “{start['text']}”…")
                await self.driver.click(start)
                continue

            nav = nav_buttons(buttons)
            if not fields:
                if nav["submit"] and not nav["next"]:
                    await self._final_submit(nav["submit"])
                    if self.done:
                        return
                    continue
                if nav["next"]:
                    await self.driver.click(nav["next"])
                    continue
                await self._user_action(
                    "Irish cannot find the application form on this page. Open the form in the browser window, "
                    "then press Continue."
                )
                continue

            sig = (self.driver.url(), tuple((f.get("label"), f.get("kind")) for f in fields))
            same = same + 1 if sig == last_sig else 0
            last_sig = sig
            if same >= 2:
                same = 0
                await self._user_action(
                    "The site stays on the same page. Look at what it shows in the browser window, fix it there, "
                    "then press Continue."
                )
                continue
            errors = await self.driver.page_errors() if same else []

            await self._fill_page(fields, errors)

            nav = nav_buttons(await self.driver.buttons())
            if nav["submit"] and not nav["next"]:
                await self._final_submit(nav["submit"])
                if self.done:
                    return
                continue
            if nav["next"]:
                self.s.update(message="Going to the next page…")
                self.s.event(f"Clicked “{nav['next']['text']}”")
                await self.driver.click(nav["next"])
                continue
            await self._user_action(
                "Irish cannot find the Next or Submit button. Go to the next page in the browser window, "
                "then press Continue."
            )
        raise Stopped(f"Irish stopped after {self.ctx.max_pages} pages. Finish the application in the browser window.")

    async def _read_page(self) -> tuple[list[dict], list[dict]]:
        """Fields and buttons. A page that is still loading (Workday) gets a few more seconds."""
        for attempt in range(4):
            fields = await self.driver.scan(self.ctx.site)
            buttons = await self.driver.buttons()
            nav = nav_buttons(buttons)
            if fields or start_button(buttons) or nav["next"] or nav["submit"] or attempt == 3:
                return fields, buttons
            await asyncio.sleep(1.5)
            await self.driver.settle()
        return [], []

    # ---- signing in ------------------------------------------------------------
    async def _sign_in(self, login: dict) -> None:
        cred = await asyncio.to_thread(self.ctx.login)
        tip = "" if cred else " Tip: save this site's login in Logins (with permission) so Irish can sign in next time."
        if login["passwords"] >= 2:  # a "Create Account" form
            if cred:
                link = sign_in_link(await self.driver.buttons())
                if link and self.sign_in_tries == 0:
                    await self.driver.click(link)
                    return
            await self._user_action(
                "The site wants you to sign in or create an account. Do it in the browser window "
                "(Irish never creates accounts for you), then press Continue." + tip
            )
            return
        if not cred or self.sign_in_tries >= 1:
            what = "Sign-in did not finish (maybe a code or a wrong password)." if cred else "The site wants you to sign in."
            await self._user_action(f"{what} Sign in in the browser window, then press Continue.{tip}")
            return
        self.sign_in_tries += 1
        self.s.update(state=SIGNING_IN, message="Signing in with your saved login…")
        await self.driver.sign_in(cred["username"], cred["password"], login)
        self.s.event("Signed in with the saved login")

    # ---- one page ------------------------------------------------------------------
    @staticmethod
    def _sig(f: dict) -> tuple:
        return (f.get("label"), f.get("kind"), f.get("section"))

    async def _fill_page(self, fields: list[dict], errors: list[str]) -> None:
        reviewed: set[tuple] = set()
        batch = fields
        for round_no in range(4):
            for i, (title, items) in enumerate(group_sections(batch)):
                self._check_stop()
                await self._do_section(title, items, errors if (round_no == 0 and i == 0) else [])
                reviewed.update(self._sig(f) for f in items)
            # Answers can reveal more questions ("If yes, explain"): handle the new required ones.
            again = await self.driver.scan(self.ctx.site)
            batch = [f for f in again if self._sig(f) not in reviewed and f.get("required")
                     and not (f.get("value") or "").strip()]
            if not batch:
                return
            for f in batch:
                f["section"] = f.get("section") or "More questions"

    async def _do_section(self, title: str, fields: list[dict], errors: list[str]) -> None:
        self.s.update(state=FILLING, section=title, message=f"Filling “{title}”…")
        plans = [plan_field(f, self.ctx.profile_values, self.saved, self.ctx.has_cover_letter) for f in fields]

        for p in plans:
            if p["ask"] and p["ai"]:
                self.s.update(message=f"Writing an answer for “{p['label'][:60]}” from your resume…")
                answer = await asyncio.to_thread(self.ctx.ai_answer, p["label"])
                if answer:
                    p.update(value=answer, source="ai", ask=False)

        asks = [p for p in plans if p["ask"]]
        if asks:
            await self._ask_user(title, asks, errors)

        self.s.update(state=FILLING, message=f"Filling “{title}”…")
        for p in plans:
            p["warning"] = await self._fill_one(p)
        await self._verify(plans)

        rows = [self._row(p) for p in plans]
        self.s.update(
            state=WAITING_FOR_REVIEW, questions=[],
            review={"section": title, "rows": rows, "errors": errors},
            message=f"“{title}” is filled in. Check it: is everything correct? Should Irish go further?",
        )
        payload = await self._wait("review")
        self.s.update(review=None)
        if payload.get("action") == "stop":
            raise Stopped(f"Stopped after “{title}”. The browser window stays open, so you can finish by hand.")

        by_id = {p["id"]: p for p in plans}
        for edit in payload.get("edits") or []:
            p = by_id.get(edit.get("field_id"))
            value = (edit.get("value") or "").strip()
            if not p or p["kind"] == "file" or value == (p.get("value") or ""):
                continue
            if p["kind"] in CHOICE_KINDS:
                value = pick_option(value, p.get("options")) or value
            p.update(value=value, source="you")
            p["warning"] = await self._fill_one(p)
            self.s.event(f"Changed “{p['label'][:60]}”")

        for p in plans:
            self.log.append(self._row(p))
        filled = sum(1 for p in plans if p["source"] not in ("empty", "manual"))
        self.s.update(filled=self.s.snapshot()["filled"] + filled)
        self.s.event(f"Filled “{title}” ({filled} field{'s' if filled != 1 else ''})")

    async def _ask_user(self, title: str, asks: list[dict], errors: list[str]) -> None:
        questions = [{
            "field_id": p["id"], "label": p["label"], "kind": p["kind"], "options": p.get("options"),
            "required": bool(p.get("required")), "reason": p.get("reason") or "",
            "can_save": bool(p.get("can_save")), "save_default": bool(p.get("save_default")),
            "sensitive": bool(p.get("sensitive")), "suggestion": p.get("value") or "",
        } for p in asks]
        self.s.update(
            state=WAITING_FOR_ANSWERS, section=title, questions=questions, errors=errors,
            message=f"Irish needs {len(asks)} answer{'s' if len(asks) != 1 else ''} for “{title}”.",
        )
        payload = await self._wait("answers")
        self.s.update(questions=[])
        answers = {a.get("field_id"): a for a in payload.get("answers") or []}
        for p in asks:
            a = answers.get(p["id"]) or {}
            value = (a.get("value") or "").strip()
            if not value:
                p.update(value="", source="empty", ask=False)
                continue
            if p["kind"] in CHOICE_KINDS:
                value = pick_option(value, p.get("options")) or value
            p.update(value=value, source="you", ask=False)
            if a.get("save") and p.get("can_save"):
                await asyncio.to_thread(self.ctx.save_answer, p["label"], p["key"], value, bool(p.get("sensitive")))
                self.saved[p["key"]] = value

    async def _fill_one(self, p: dict) -> str | None:
        source = p["source"]
        if source in ("empty", "manual", "site"):
            return None
        if p["kind"] == "file":
            path = await asyncio.to_thread(
                self.ctx.resume_file if p.get("file_role") == "resume" else self.ctx.cover_letter_file
            )
            if not path:
                p.update(source="manual", value="")
                return None
            p["value"] = Path(path).name
            return await self.driver.fill(p, str(path))
        if source == "cover_letter":
            p["value"] = await asyncio.to_thread(self.ctx.cover_letter_text)
        if not (p.get("value") or "").strip():
            return None
        return await self.driver.fill(p, p["value"])

    async def _verify(self, plans: list[dict]) -> None:
        """Read the values back: warn when the site did not keep one."""
        check = [p for p in plans if p["source"] not in ("empty", "manual", "site") and not p.get("warning")]
        values = await self.driver.read_values([p["id"] for p in check])
        for p in check:
            actual = values.get(p["id"])
            if actual is None:
                continue
            want = (p.get("value") or "").strip().lower()
            got = (actual or "").strip().lower()
            if p["kind"] in ("combo", "listbox") and actual.strip():
                p["value"] = actual.strip()  # show what the site picked
            if p["kind"] == "file":
                ok = bool(got)
            elif p["kind"] == "checkbox":
                ok = (got == "yes") == (want in ("yes", "true", "checked"))
            elif p["kind"] in ("tel", "combo", "date", "number"):
                ok = bool(got)
            else:
                ok = bool(got) and (got == want or want in got or got in want)
            if not ok:
                p["warning"] = "The site did not keep this value. Check it in the browser window."

    def _row(self, p: dict) -> dict:
        return {
            "field_id": p["id"], "label": p["label"], "kind": p["kind"], "options": p.get("options"),
            "required": bool(p.get("required")), "sensitive": bool(p.get("sensitive")),
            "section": self.s.snapshot()["section"],
            "value": p.get("value") or "", "display": display_value(p),
            "source": p["source"], "source_label": SOURCE_LABELS.get(p["source"], p["source"]),
            "warning": p.get("warning"),
            "editable": p["kind"] != "file" and p["source"] != "manual",
        }

    # ---- submit -----------------------------------------------------------------------
    async def _final_submit(self, button: dict) -> None:
        who = self.ctx.company or "this company"
        self.s.update(
            state=WAITING_FOR_SUBMIT, summary=summary_by_section(self.log), questions=[], review=None,
            message=f"Everything is filled in. Submit this application to {who}?",
        )
        payload = await self._wait("submit")
        if not payload.get("approve"):
            raise Stopped(
                "Not submitted. The browser window stays open: check it and submit it yourself if you want, "
                "then press “Mark as submitted”."
            )
        self.s.update(state=SUBMITTING, message="Submitting…")
        self.s.event("You approved: submitting")
        self.submit_clicked = True
        await self.driver.click(button)
        for _ in range(20):
            if looks_submitted(await self.driver.page_text()):
                await self._finish_submitted()
                return
            await asyncio.sleep(1)
        errors = await self.driver.page_errors()
        if errors:
            self.submit_clicked = False
            self.s.update(state=FILLING, errors=errors, message="The site found a problem. Irish will check the page again.")
            self.s.event("The site did not accept the application yet")
            return
        raise Stopped(
            "Irish clicked Submit but did not see a confirmation. Check the browser window: if it was sent, "
            "press “Mark as submitted”."
        )

    async def _finish_submitted(self) -> None:
        job = await asyncio.to_thread(self.ctx.mark_submitted, self.log, self.ctx.site)
        self.done = True
        self.s.update(
            state=SUBMITTED, questions=[], review=None,
            job={"id": job.get("id"), "title": job.get("title"), "company": job.get("company")} if job else None,
            message="Submitted! The job was added to the Job Tracker.",
        )
        self.s.event("Application submitted")


__all__ = ["AgentContext", "ApplyAgent", "ApplySession", "Stopped", "FAILED", "SUBMITTED", "STOPPED"]
