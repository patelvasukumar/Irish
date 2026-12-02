"""
C9 - Apply session states and what the user may do in each one
(pure rules, no imports from other app files).

    starting -> opening -> signing_in -> filling
      filling -> waiting_for_answers   (Irish needs information)
              -> waiting_for_review    ("Is all this correct? Go further?")
              -> waiting_for_submit    ("Submit this application?")
              -> needs_user_action     (CAPTCHA, code, account: do it in the browser)
    -> submitting -> submitted | stopped | failed
"""
from __future__ import annotations

from datetime import datetime

STARTING = "starting"
OPENING = "opening"
SIGNING_IN = "signing_in"
FILLING = "filling"
WAITING_FOR_ANSWERS = "waiting_for_answers"
WAITING_FOR_REVIEW = "waiting_for_review"
WAITING_FOR_SUBMIT = "waiting_for_submit"
NEEDS_USER_ACTION = "needs_user_action"
SUBMITTING = "submitting"
SUBMITTED = "submitted"
STOPPED = "stopped"
FAILED = "failed"

STATE_LABELS = {
    STARTING: "Starting",
    OPENING: "Opening the job site",
    SIGNING_IN: "Signing in",
    FILLING: "Filling in the application",
    WAITING_FOR_ANSWERS: "Needs your answers",
    WAITING_FOR_REVIEW: "Check this section",
    WAITING_FOR_SUBMIT: "Ready to submit",
    NEEDS_USER_ACTION: "Your turn in the browser",
    SUBMITTING: "Submitting",
    SUBMITTED: "Submitted",
    STOPPED: "Stopped",
    FAILED: "Could not finish",
}

WAITING_STATES = (WAITING_FOR_ANSWERS, WAITING_FOR_REVIEW, WAITING_FOR_SUBMIT, NEEDS_USER_ACTION)
DONE_STATES = (SUBMITTED, STOPPED, FAILED)

# command -> the states it is allowed in
COMMANDS = {
    "answers": (WAITING_FOR_ANSWERS,),
    "review": (WAITING_FOR_REVIEW,),
    "submit": (WAITING_FOR_SUBMIT,),
    "continue": (NEEDS_USER_ACTION,),
    "stop": tuple(s for s in STATE_LABELS if s not in DONE_STATES),
    "close": DONE_STATES,
}

SOURCE_LABELS = {
    "profile": "Profile", "default": "Irish default", "saved": "Saved answer",
    "resume_file": "Tailored resume", "cover_letter": "Cover letter", "site": "Already on the site",
    "ai": "AI guess", "you": "You", "empty": "Left empty", "manual": "Do it in the browser",
}


class CommandError(ValueError):
    """A command that does not fit the session's state (HTTP 409)."""


def check_command(state: str, command: str) -> None:
    allowed = COMMANDS.get(command)
    if allowed is None:
        raise CommandError(f"Unknown command '{command}'")
    if state not in allowed:
        raise CommandError(
            f"The apply agent is “{STATE_LABELS.get(state, state)}”, so “{command}” cannot be used now."
        )


def is_done(state: str) -> bool:
    return state in DONE_STATES


def summary_by_section(log: list[dict]) -> list[dict]:
    """Everything filled so far, grouped by section (the final 'Submit?' summary)."""
    out: list[dict] = []
    for row in log:
        title = row.get("section") or "Application form"
        if not out or out[-1]["section"] != title:
            out.append({"section": title, "rows": []})
        out[-1]["rows"].append(row)
    return out


def tracker_note(log: list[dict], site: str, when: datetime | None = None) -> str:
    """Short note for the Job Tracker: what the apply agent sent (personal answers hidden)."""
    when = when or datetime.now()
    lines = [f"Applied with the Irish apply agent on {when:%Y-%m-%d %H:%M} ({site})."]
    for row in log:
        if row.get("source") in ("empty",):
            continue
        value = "(answered)" if row.get("sensitive") else (row.get("display") or row.get("value") or "")
        lines.append(f"- {row.get('label')}: {value[:120]}")
    return "\n".join(lines[:60])
