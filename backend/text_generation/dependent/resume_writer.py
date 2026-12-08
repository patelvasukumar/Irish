"""
C2 - Resume writer. Combines C1 (skills), C4 (graph context) and the LLM
to write the tailored resume (flow step 6).
"""
from __future__ import annotations

import re

from backend.graph_rag.dependent.graph_service import get_graph
from backend.text_generation.dependent.llm_factory import get_llm
from backend.text_generation.independent.llm_providers import LLMError, StubProvider
from backend.text_generation.independent.prompts import (
    RESUME_SYSTEM,
    build_resume_prompt,
    resume_honesty_check,
    template_tailor,
)
from backend.text_recognition.independent.skill_extractor import (
    analyse_document,
    compare_skills,
    normalize_text,
    split_sections,
)
from configuration.settings import settings


_CHATTER_START = re.compile(
    r"(?i)^\s*(?:(?:sure|certainly|of course|okay|ok|absolutely)[,!.]*\s*)?"
    r"(?:here(?:'s|’s| is)|below is|i(?:'ve|’ve| have) (?:tailored|rewritten|updated|revised))\b[^\n]*\n"
)
_CHATTER_END = re.compile(
    r"(?i)^(?:let me know|i hope|hope this|feel free|note:|notes:|key changes|changes made|"
    r"i(?:'ve|’ve| have) (?:highlighted|emphasized|focused|reordered|tailored)|this (?:tailored )?resume (?:highlights|emphasizes|focuses))"
)


def _clean_markdown(text: str) -> str:
    """Strip code fences and the chatter some models add before or after the resume."""
    text = (text or "").strip()
    fenced = re.search(r"```[a-zA-Z]*[ \t]*\n(.*?)(?:\n```|$)", text, re.S)
    if fenced and fenced.group(1).strip():
        text = fenced.group(1)  # the resume is the block inside the fence
    text = _CHATTER_START.sub("", text.strip(), count=1)
    # Start at the name heading when a short note comes before it. Only a real
    # "# " heading counts: "## Summary" must not cut off the name and contact line.
    first_heading = re.search(r"(?m)^# ", text)
    if first_heading and 0 < first_heading.start() < 300:
        text = text[first_heading.start():]
    # Drop closing remarks ("Let me know if ...") after the resume.
    parts = re.split(r"\n\s*\n", text.strip())
    while len(parts) > 1 and (_CHATTER_END.match(parts[-1].strip()) or parts[-1].strip() in ("---", "***")):
        parts.pop()
    text = "\n\n".join(parts).strip()
    first = text.split("\n", 1)[0].strip()
    if not re.search(r"(?m)^# ", text) and first and not first.startswith("#") and len(first.split()) <= 6 \
            and not re.search(r"[:@|.!?]$|[:@|]", first):
        text = "# " + text  # the name line is the title of the saved DOCX / PDF
    return text


MIN_RESUME_WORDS = 40


def _looks_like_a_resume(text: str) -> bool:
    """A refusal or a one-line answer is not a resume: the offline template is used instead."""
    lines = [l for l in text.splitlines() if l.strip()]
    return len(text.split()) >= MIN_RESUME_WORDS and (bool(re.search(r"(?m)^#{1,3} ", text)) or len(lines) >= 5)


def analyse_match(resume_text: str, posting_text: str) -> dict:
    """C1 + C4: skills in both documents, match and related graph skills."""
    resume = analyse_document(resume_text, "resume")
    posting = analyse_document(posting_text, "posting")
    comparison = compare_skills(resume["skills"], posting["skills"])
    graph = get_graph()
    related = graph.related_skills_for_gap(
        candidate_skills=resume["skills"], missing_skills=comparison["missing"]
    )
    return {
        "resume": resume,
        "posting": posting,
        **comparison,
        "related": related,  # [{missing, related_skill_you_have, relation}]
        "role_skills": graph.skills_for_title(posting.get("title") or ""),
        "graph_backend": graph.backend_name,
    }


def tailor_resume(
    resume_text: str,
    posting_text: str,
    extra_instructions: str = "",
    provider: str | None = None,
) -> dict:
    analysis = analyse_match(resume_text, posting_text)
    related_have = sorted({r["related_skill_you_have"] for r in analysis["related"]})
    llm = get_llm(provider)
    used = llm.describe()
    warning = None

    if isinstance(llm, StubProvider):
        text = None
    else:
        try:
            raw = llm.generate(
                RESUME_SYSTEM,
                build_resume_prompt(
                    resume_text, posting_text, analysis["matched"], analysis["missing"],
                    related_have, extra_instructions,
                ),
            )
            text = _clean_markdown(raw)
            if not _looks_like_a_resume(text):
                raise LLMError("The AI model's answer did not look like a resume")
        except LLMError as exc:
            if not settings.llm_fallback_to_stub:
                raise
            warning = f"{exc} - used the offline template instead."
            text = None

    if text is None:
        text = template_tailor(
            split_sections(normalize_text(resume_text)),
            analysis["posting"].get("title"),
            analysis["posting"].get("company"),
            analysis["matched"],
            related_have,
            analysis["resume"]["skills"],
        )
        used = {"provider": "stub", "model": "template"}

    # Tell the user about anything that is not in the original resume.
    checks = resume_honesty_check(text, resume_text, analysis["posting"].get("title"))
    return {"tailored_resume": text, "analysis": analysis, "llm": used, "warning": warning, **checks}
