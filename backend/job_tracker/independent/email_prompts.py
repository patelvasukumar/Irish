"""
C7 + C2 - Ask the text generation model to sort a job email.

The rule-based classifier (email_classifier.py) decides most emails at once.
When it is not sure, the LLM reads the subject, the sender and a short
snippet and answers in JSON. Pure functions only: building the prompt,
reading the answer and choosing between the two results.

Privacy (risk R9): an email with no job signal at all (no job words, not
from a hiring system) is never sent to the model.
"""
from __future__ import annotations

import json
import re

from backend.job_tracker.independent.email_classifier import JobStatus

SNIPPET_FOR_LLM = 800  # characters of the email body the model may see

EMAIL_SYSTEM = (
    "You sort emails for a job seeker's application tracker. "
    "Decide if the email is about one of the user's job applications and, if it is, "
    "which status it means:\n"
    '- "Applied": the company confirms it received the application\n'
    '- "Interview in progress": an interview, phone screen, assessment or next step is offered or scheduled\n'
    '- "Rejected": the company will not move forward with the user\n'
    '- "Successful": the user gets a job offer\n'
    "Job alerts, newsletters, ads and recruiter mass mail about OTHER jobs are not about an application "
    '(is_job=false). If it is about an application but the status is unclear, use "status": null.\n'
    'Answer with JSON only, no other text: {"is_job": true or false, "status": "Applied" | '
    '"Interview in progress" | "Rejected" | "Successful" | null, "reason": "a few words"}'
)

_STATUS_BY_NAME = {s.value.lower(): s for s in JobStatus}
_STATUS_BY_NAME.update({"interview": JobStatus.INTERVIEW, "offer": JobStatus.SUCCESSFUL,
                        "rejection": JobStatus.REJECTED, "received": JobStatus.APPLIED})


def build_email_prompt(subject: str, sender: str, snippet: str = "") -> str:
    body = " ".join((snippet or "").split())[:SNIPPET_FOR_LLM]
    return f"From: {sender}\nSubject: {subject}\n\nEmail text (shortened):\n{body or '(empty)'}"


def parse_email_answer(text: str) -> dict | None:
    """The model's JSON answer -> {'is_job', 'status', 'reason'}; None if it cannot be read."""
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("is_job"), bool):
        return None
    status = data.get("status")
    parsed_status = None
    if isinstance(status, str) and status.strip().lower() not in ("", "null", "none", "unknown"):
        parsed_status = _STATUS_BY_NAME.get(status.strip().lower())
        if parsed_status is None:
            return None  # a status we do not know: do not guess
    if not data["is_job"]:
        parsed_status = None
    return {"is_job": data["is_job"], "status": parsed_status, "reason": str(data.get("reason") or "")[:200]}


def has_job_signal(rule_result: dict) -> bool:
    """True when the rules saw at least one job word or a hiring-system sender."""
    return rule_result.get("is_job") or bool(rule_result.get("signals"))


def needs_llm(rule_result: dict, mode: str) -> bool:
    """
    mode 'rules'  -> never ask the model
    mode 'llm'    -> ask for every email with a job signal
    mode 'hybrid' -> ask only when the rules are unsure (default)
    """
    if mode == "rules" or not has_job_signal(rule_result):
        return False
    if mode == "llm":
        return True
    if not rule_result["is_job"]:
        return True  # job words, but no rule matched
    return rule_result["status"] is None or rule_result["confidence"] < 0.65


def combine(rule_result: dict, llm_result: dict | None, llm_name: str) -> dict:
    """The model's answer wins when it could be read; otherwise the rules' answer is kept."""
    if llm_result is None:
        return {**rule_result, "classified_by": "rules"}
    if llm_result["is_job"]:
        status = llm_result["status"] or rule_result.get("status")
        confidence = max(rule_result.get("confidence") or 0.0, 0.75 if llm_result["status"] else 0.6)
    else:
        status, confidence = None, 0.0
    return {
        "is_job": llm_result["is_job"],
        "status": status,
        "confidence": round(confidence, 2),
        "reason": f"AI: {llm_result['reason']}" if llm_result["reason"] else "AI decision",
        "classified_by": llm_name,
    }
