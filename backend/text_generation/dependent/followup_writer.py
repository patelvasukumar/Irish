"""
C2 - Follow-up email writer. Same pattern as the cover letter writer: free
LLM first, offline template as a fallback, then the honesty checks.
"""
from __future__ import annotations

from backend.text_generation.dependent.llm_factory import get_llm
from backend.text_generation.independent.cover_letter_prompts import unsupported_numbers, unsupported_skills
from backend.text_generation.independent.followup_prompts import (
    FOLLOW_UP_SYSTEM,
    build_follow_up_prompt,
    default_subject,
    parse_email,
    template_follow_up,
)
from backend.text_generation.independent.llm_providers import LLMError, StubProvider
from backend.text_recognition.independent.skill_extractor import analyse_document, compare_skills
from configuration.settings import settings

MIN_EMAIL_WORDS = 30


def write_follow_up(
    *,
    title: str,
    company: str,
    applied_on: str,
    days_since: int,
    name: str,
    contact: str,
    resume_text: str = "",
    posting_text: str = "",
    follow_up_number: int = 1,
    extra_instructions: str = "",
    provider: str | None = None,
) -> dict:
    matched: list[str] = []
    missing: list[str] = []
    if resume_text and posting_text:
        cmp = compare_skills(analyse_document(resume_text, "resume")["skills"],
                             analyse_document(posting_text, "posting")["skills"])
        matched, missing = cmp["matched"], cmp["missing"]

    llm = get_llm(provider)
    used = llm.describe()
    warning = None
    subject = body = None

    if not isinstance(llm, StubProvider):
        try:
            raw = llm.generate(FOLLOW_UP_SYSTEM, build_follow_up_prompt(
                title, company, applied_on, days_since, resume_text, posting_text, matched,
                follow_up_number, extra_instructions,
            ))
            subject, body = parse_email(raw, default_subject(title, company))
            if len(body.split()) < MIN_EMAIL_WORDS:
                raise LLMError("The AI model returned an email that was too short")
        except LLMError as exc:
            if not settings.llm_fallback_to_stub:
                raise
            warning = f"{exc} - used the offline template instead."
            subject = body = None

    if body is None:
        subject, body = template_follow_up(name, contact, title, company, applied_on, matched, follow_up_number)
        used = {"provider": "stub", "model": "template"}

    return {
        "subject": subject, "body": body, "llm": used, "warning": warning,
        "check_skills": unsupported_skills(body, missing),
        # The applied date and "N days ago" are facts we gave it, so they are allowed.
        "check_numbers": unsupported_numbers(
            f"{subject}\n{body}", resume_text, posting_text, applied_on, str(days_since)
        ),
    }
