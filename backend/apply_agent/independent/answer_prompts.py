"""
C9 - Prompt for long written questions on an application form
("Why do you want to work here?"). The answer must come from the resume;
when the resume has nothing to say, the model replies UNKNOWN and Irish
asks the user instead (pure functions).
"""
from __future__ import annotations

import re

ANSWER_SYSTEM = (
    "You help a job seeker fill in one question on an online job application. "
    "Answer in the first person, as the candidate, using ONLY facts from the resume (and the cover letter "
    "if there is one). Rules:\n"
    "1. Never invent employers, dates, degrees, numbers, skills or results.\n"
    "2. Plain text, 2 to 5 sentences, under 120 words. No greeting, no sign-off, no Markdown.\n"
    "3. If the resume does not give you what the question needs (for example salary, notice period, "
    "start date, references or personal facts), reply with exactly: UNKNOWN"
)

_UNKNOWN = re.compile(
    r"^\W*unknown\W*$|not (mentioned|stated|provided|specified) in the resume|i (do not|don't) know|"
    r"cannot (answer|determine)|no information",
    re.I,
)


def build_answer_prompt(question: str, resume_text: str, posting_text: str = "", cover_letter: str = "",
                        title: str | None = None, company: str | None = None) -> str:
    job = " at ".join(x for x in (title, company) if x) or "this job"
    parts = [
        f"Job: {job}",
        f"Question on the application form: {question}",
        "",
        "Candidate's resume:",
        (resume_text or "")[:8000],
    ]
    if cover_letter:
        parts += ["", "Candidate's cover letter for this job:", cover_letter[:4000]]
    if posting_text:
        parts += ["", "Job posting (for context only, do not copy it):", posting_text[:4000]]
    parts += ["", "Write the answer now (or UNKNOWN)."]
    return "\n".join(parts)


def parse_answer(raw: str | None) -> str | None:
    """The model's answer, or None when it had nothing honest to say."""
    text = (raw or "").strip().strip('"').strip()
    text = re.sub(r"^(answer|response)\s*:\s*", "", text, flags=re.I).strip()
    if not text or _UNKNOWN.search(text) or len(text.split()) < 4:
        return None
    return text[:1500]
