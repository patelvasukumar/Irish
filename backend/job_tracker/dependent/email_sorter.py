"""
C7 job tracker agent + C2 text generation: sort one email.

1. The rules decide (fast, on the laptop).
2. If the rules are unsure and the email has some job signal, the LLM chosen in
   configuration/settings.py reads the subject, sender and a short snippet and
   answers in JSON (EMAIL_CLASSIFIER=hybrid, the default).
3. If the model is not reachable (or it is the offline stub), the rules' answer is used.

EMAIL_CLASSIFIER=rules keeps every email on the laptop; =llm asks the model for
every email with a job signal.
"""
from __future__ import annotations

import logging

from backend.job_tracker.independent.email_classifier import classify_email, is_job_board
from backend.job_tracker.independent.email_prompts import (
    EMAIL_SYSTEM,
    build_email_prompt,
    combine,
    needs_llm,
    parse_email_answer,
)
from backend.text_generation.dependent.llm_factory import get_llm
from backend.text_generation.independent.llm_providers import StubProvider
from configuration.settings import settings

log = logging.getLogger("irish.email_sorter")


def sort_email(subject: str, sender: str, snippet: str = "", use_llm: bool = True) -> dict:
    """
    Same result shape as classify_email(), plus 'classified_by' ('rules' or 'provider:model')
    and 'llm_tried' (the model was asked, even if it did not answer).
    """
    rules = classify_email(subject, sender, snippet)
    mode = settings.email_classifier
    if is_job_board(sender) and not rules["is_job"]:
        # LinkedIn / Indeed job alerts list OTHER jobs; a model may mistake one for an
        # interview at a company the user applied to. Applications on a job board are
        # found by the rules ("Your application was sent to ...").
        return {**rules, "classified_by": "rules", "llm_tried": False}
    if not use_llm or not needs_llm(rules, mode):
        return {**rules, "classified_by": "rules", "llm_tried": False}
    llm = get_llm()
    if isinstance(llm, StubProvider):
        return {**rules, "classified_by": "rules", "llm_tried": False}
    try:
        answer = llm.generate(EMAIL_SYSTEM, build_email_prompt(subject, sender, snippet))
    except Exception as exc:  # noqa: BLE001 - model offline, timeout, quota: keep the rules' answer
        log.info("Email sorting by %s failed (%s); using the rules.", llm.name, exc)
        return {**rules, "classified_by": "rules", "llm_tried": True}
    parsed = parse_email_answer(answer)
    if parsed is None:
        log.info("Could not read the model's answer for %r; using the rules.", subject[:60])
    described = llm.describe()
    return {**combine(rules, parsed, f"{described['provider']}:{described['model']}"), "llm_tried": True}
