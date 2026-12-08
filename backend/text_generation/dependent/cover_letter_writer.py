"""
C2 - Cover letter writer. Same pipeline as the resume writer: C1 skills +
C4 graph context + the free LLM, with the offline template as a fallback.
"""
from __future__ import annotations

from backend.text_generation.dependent.llm_factory import get_llm
from backend.text_generation.dependent.resume_writer import analyse_match
from backend.text_generation.independent.cover_letter_prompts import (
    COVER_LETTER_SYSTEM,
    DEFAULT_TONE,
    TONES,
    build_cover_letter_prompt,
    clean_letter,
    template_cover_letter,
    unsupported_numbers,
    unsupported_skills,
)
from backend.text_generation.independent.llm_providers import LLMError, StubProvider
from backend.text_recognition.independent.skill_extractor import extract_skills, normalize_text, split_sections
from configuration.settings import settings

MIN_LETTER_WORDS = 60  # shorter answers from a model are treated as a failure


def write_cover_letter(
    resume_text: str,
    posting_text: str,
    tone: str = DEFAULT_TONE,
    extra_instructions: str = "",
    provider: str | None = None,
) -> dict:
    tone = tone if tone in TONES else DEFAULT_TONE
    analysis = analyse_match(resume_text, posting_text)
    related_have = sorted({r["related_skill_you_have"] for r in analysis["related"]})
    llm = get_llm(provider)
    used = llm.describe()
    warning = None
    text = None

    if not isinstance(llm, StubProvider):
        try:
            raw = llm.generate(
                COVER_LETTER_SYSTEM,
                build_cover_letter_prompt(
                    resume_text, posting_text, analysis["matched"], analysis["missing"],
                    related_have, tone, extra_instructions,
                ),
            )
            text = clean_letter(raw)
            if len(text.split()) < MIN_LETTER_WORDS:
                raise LLMError("The AI model returned a letter that was too short")
        except LLMError as exc:
            if not settings.llm_fallback_to_stub:
                raise
            warning = f"{exc} - used the offline template instead."
            text = None

    if text is None:
        text = template_cover_letter(
            split_sections(normalize_text(resume_text)),
            analysis["posting"].get("title"),
            analysis["posting"].get("company"),
            analysis["matched"],
            analysis["missing"],
            analysis["resume"]["skills"],
        )
        used = {"provider": "stub", "model": "template"}

    # Small models sometimes ignore "never invent" - tell the user what to check.
    return {
        "cover_letter": text, "tone": tone, "analysis": analysis, "llm": used, "warning": warning,
        # Skills the job wants that are not on the resume, and any other skill the letter
        # claims that the resume does not list ("I know Kubernetes well").
        "check_skills": unsupported_skills(
            text, sorted(set(analysis["missing"]) | (set(extract_skills(text)) - set(extract_skills(resume_text))))
        ),
        "check_numbers": unsupported_numbers(text, resume_text, posting_text),
    }
