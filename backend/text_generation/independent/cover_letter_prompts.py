"""C2 - prompt and offline template for the cover letter writer (pure functions)."""
from __future__ import annotations

import re
from datetime import date

TONES = {
    "professional": "confident, clear and professional",
    "enthusiastic": "warm and enthusiastic, but still professional (no exclamation marks in every sentence)",
    "concise": "short and direct: three short paragraphs, under 220 words in total",
}
DEFAULT_TONE = "professional"

COVER_LETTER_SYSTEM = (
    "You are an expert Canadian career coach writing cover letters for students and new graduates. "
    "Write a one-page cover letter for the given job using ONLY facts from the candidate's resume. Rules:\n"
    "1. NEVER invent jobs, employers, degrees, dates, certifications, numbers or skills. "
    "Do NOT add any number, percentage or result (like 'improved X by 20%') unless that exact number "
    "is written in the resume.\n"
    "2. Open with the exact job title and company, and one sentence on why this role fits the candidate.\n"
    "3. In the middle, connect 2-3 concrete things from the resume (projects, jobs, results) to what the job asks for. "
    "Use the job posting's wording for skills the candidate really has.\n"
    "4. For skills the candidate does not have, do not claim them. Do not list them either: mention at most "
    "one or two, in one short sentence, as something the candidate is keen to learn.\n"
    "Do not copy sentences from the job posting; describe the candidate's own experience instead.\n"
    "5. Close by asking for an interview and thanking the reader.\n"
    "6. Format: the candidate's name, then their contact line, then the date, a blank line, "
    "'Dear Hiring Manager,' (or the hiring manager's name if the posting gives one), the body paragraphs, "
    "then 'Sincerely,' and the candidate's name. Plain text paragraphs, no Markdown headings, no bullet lists.\n"
    "7. Keep it under 350 words. Do not add any commentary before or after the letter."
)


def build_cover_letter_prompt(
    resume_text: str,
    posting_text: str,
    matched: list[str],
    missing: list[str],
    related: list[str],
    tone: str = DEFAULT_TONE,
    extra_instructions: str = "",
    today: date | None = None,
) -> str:
    tone_text = TONES.get(tone, TONES[DEFAULT_TONE])
    return f"""JOB POSTING:
\"\"\"
{posting_text[:6000]}
\"\"\"

CANDIDATE RESUME:
\"\"\"
{resume_text[:8000]}
\"\"\"

SKILL ANALYSIS:
- Skills the candidate has that the job wants (focus on these): {', '.join(matched) or 'none'}
- Skills the job wants that the candidate does NOT have (never claim them): {', '.join(missing) or 'none'}
- Related skills the candidate has that are worth mentioning: {', '.join(related) or 'none'}

TONE: {tone_text}
DATE: {(today or date.today()).strftime('%B %d, %Y').replace(' 0', ' ')}

{('EXTRA INSTRUCTIONS FROM THE USER: ' + extra_instructions) if extra_instructions else ''}

Write the cover letter now."""


def clean_letter(text: str) -> str:
    """Strip code fences, Markdown markup and chatter some models add."""
    text = (text or "").strip()
    # Drop a leading "Here is your cover letter:" style line, then code fences.
    text = re.sub(r"^(?:sure[,!.]?\s*)?here(?:'s|’s| is) (?:your|the|a) [^\n]*?:\s*\n", "", text, flags=re.I)
    text = re.sub(r"^```[a-z]*\s*|\s*```$", "", text.strip())
    text = re.sub(r"^#+\s*", "", text, flags=re.M)        # headings -> plain lines
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)           # **bold** -> bold
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # Closing remarks to the user after the letter ("Let me know if you'd like changes!")
    parts = re.split(r"\n\s*\n", text)
    while len(parts) > 1 and _REMARK.match(parts[-1].strip()):
        parts.pop()
    return "\n\n".join(parts).strip()


_REMARK = re.compile(
    r"(?i)^(?:---+\s*)?(?:let me know|i hope (?:this|that)|hope this|feel free|note:|notes:|"
    r"this (?:cover )?letter (?:highlights|emphasizes|focuses)|i(?:'ve|’ve| have) (?:kept|written|highlighted|tailored))"
)


_LEARNING = re.compile(
    r"\b(learn\w*|eager|keen|grow\w*|develop my|build my|new to|explore|curious|interest\w* in"
    r"|opportunit\w*|drawn to)\b", re.I
)


def unsupported_skills(letter: str, missing: list[str]) -> list[str]:
    """
    Skills the job wants that are NOT on the resume, but the letter mentions as
    if the candidate has them. Mentions next to "eager to learn" etc. are fine.
    """
    from backend.text_recognition.independent.skill_extractor import extract_skills

    flagged: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", letter or ""):
        if _LEARNING.search(sentence):
            continue
        for skill in extract_skills(sentence):
            if skill in missing and skill not in flagged:
                flagged.append(skill)
    return flagged


_NUMBER = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s*(?:%|percent\b|\+)?", re.I)


def _key(raw: str) -> str:
    """'20 percent' / '20 %' -> '20%', '$1,200' -> '1200', '30+' stays '30+'."""
    key = re.sub(r"[\s,$]", "", raw.lower())
    return key.replace("percent", "%")


def _numbers(text: str) -> set[str]:
    keys = {_key(m.group(0)) for m in _NUMBER.finditer(text or "")}
    return keys | {k.rstrip("+") for k in keys if not k.endswith("%")}


def number_keys(text: str) -> set[str]:
    """Every number in the text, written the same way unsupported_numbers() reports it."""
    return {_key(m.group(0)) for m in _NUMBER.finditer(text or "")}


def unsupported_numbers(letter: str, *sources: str, today: date | None = None) -> list[str]:
    """
    Numbers and percentages in the letter that appear in none of the sources
    (resume, posting). Models like to invent results such as "improved X by 20%".
    The letter's date is allowed.
    """
    allowed: set[str] = set()
    for src in sources:
        allowed |= _numbers(src)
    d = today or date.today()
    allowed |= {str(d.year), str(d.day)}
    flagged: list[str] = []
    for m in _NUMBER.finditer(letter or ""):
        key = _key(m.group(0))
        # A percentage must appear as a percentage; "30+" in the resume allows "30" but not "30%".
        ok = key in allowed if key.endswith("%") else (key in allowed or key.rstrip("+") in allowed)
        if not ok and key not in flagged:
            flagged.append(key)
    return flagged


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def template_cover_letter(
    sections: dict[str, str],
    posting_title: str | None,
    company: str | None,
    matched: list[str],
    missing: list[str],
    all_resume_skills: list[str],
    today: date | None = None,
) -> str:
    """
    Offline (stub) cover letter - no AI. Used when no free LLM is reachable so
    the demo never breaks. Uses only what is in the resume: name, contact line,
    summary, matching skills and the first experience / project lines.
    """
    header = [l.strip().lstrip("# ").strip() for l in sections.get("header", "").splitlines() if l.strip()]
    name = header[0] if header else "Your Name"
    contact = " | ".join(header[1:3])
    role = posting_title or "this position"
    at = f" at {company}" if company else ""
    focus = matched[:4] or all_resume_skills[:4]

    def first_lines(key: str, n: int) -> list[str]:
        """Achievement bullets first (lines starting with - * •), job/project titles only if none."""
        raw = [l.strip() for l in sections.get(key, "").splitlines() if l.strip()]
        bullets = [l.lstrip("-*• ").strip() for l in raw if l[:1] in "-*•"]
        return (bullets or raw)[:n]

    highlights = first_lines("experience", 2) + first_lines("projects", 2)
    summary = " ".join(sections.get("summary", "").split())

    paras = [
        f"I am writing to apply for the {role} position{at}. "
        + (f"A quick summary of my background: {summary.rstrip('.')}. " if summary else "")
        + (f"My background in {_join(focus)} matches what you are looking for." if focus else ""),
    ]
    if highlights:
        paras.append(
            "Some of the work I am most proud of: "
            + "; ".join(h.rstrip(".") for h in highlights[:3])
            + ". These experiences taught me to learn quickly, work well with a team and deliver results."
        )
    if missing:
        paras.append(
            f"I am also keen to keep growing, including in {_join(missing[:3])}, "
            "and I learn new tools quickly on the job."
        )
    paras.append(
        f"Thank you for considering my application. I would welcome the chance to discuss how I can "
        f"contribute to {company or 'your team'} in an interview."
    )

    when = (today or date.today()).strftime("%B %d, %Y").replace(" 0", " ")
    top = "\n".join([name] + ([contact] if contact else []) + [when])
    return f"{top}\n\nDear Hiring Manager,\n\n" + "\n\n".join(paras) + f"\n\nSincerely,\n{name}"
