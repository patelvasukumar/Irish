"""C2 - prompt templates for the resume writer (pure functions)."""
from __future__ import annotations

RESUME_SYSTEM = (
    "You are an expert Canadian resume writer helping students and new graduates. "
    "Rewrite the candidate's resume so it targets the given job posting. Rules:\n"
    "1. NEVER invent jobs, employers, degrees, dates, certifications or skills the candidate does not have.\n"
    "2. Reorder and reword existing content so the most relevant experience and skills come first.\n"
    "3. Use the job posting's wording for skills the candidate really has.\n"
    "4. Use strong action verbs and quantify results only when numbers exist in the source.\n"
    "5. Keep it to one or two pages, Canadian format (no photo, age or marital status).\n"
    "6. Output Markdown only: '# Name' on the first line, contact line, then '## ' section headings "
    "(Summary, Skills, Experience, Projects, Education, Certifications as available) and '- ' bullets.\n"
    "7. Do not add any commentary before or after the resume."
)


def build_resume_prompt(
    resume_text: str,
    posting_text: str,
    matched: list[str],
    missing: list[str],
    related: list[str],
    extra_instructions: str = "",
) -> str:
    return f"""JOB POSTING:
\"\"\"
{posting_text[:6000]}
\"\"\"

CANDIDATE RESUME:
\"\"\"
{resume_text[:8000]}
\"\"\"

SKILL ANALYSIS:
- Skills the candidate has that the job wants (put these first): {', '.join(matched) or 'none'}
- Skills the job wants that the candidate does NOT list (do not claim them; you may mention
  related experience honestly): {', '.join(missing) or 'none'}
- Related skills from the skill graph that the candidate has and are worth highlighting: {', '.join(related) or 'none'}

{('EXTRA INSTRUCTIONS FROM THE USER: ' + extra_instructions) if extra_instructions else ''}

Write the tailored resume now."""


def profile_to_resume_text(profile: dict) -> str:
    """Turn the profile form into plain resume text (used when there is no resume)."""
    lines: list[str] = [f"# {profile.get('full_name') or 'Your Name'}"]
    contact = " | ".join(
        x for x in [profile.get("email"), profile.get("phone"), profile.get("city"),
                    profile.get("province"), profile.get("linkedin"), profile.get("github")] if x
    )
    if contact:
        lines.append(contact)
    if profile.get("summary"):
        lines += ["", "## Summary", profile["summary"]]
    skills = [s.strip() for s in profile.get("skills") or [] if (s or "").strip()]
    if skills:
        lines += ["", "## Skills", ", ".join(skills)]
    if profile.get("experience"):
        lines += ["", "## Experience"]
        for job in profile["experience"]:
            lines.append(
                f"{job.get('title', '')} - {job.get('company', '')} "
                f"({job.get('start', '')} - {job.get('end') or 'Present'}) {job.get('location') or ''}".strip()
            )
            for b in job.get("bullets", []):
                if (b or "").strip():  # an empty line in the form is not a bullet
                    lines.append(f"- {b.strip()}")
    if profile.get("projects"):
        lines += ["", "## Projects"]
        for p in profile["projects"]:
            lines.append(f"{p.get('name', '')}: {p.get('description', '')}")
            tech = [t.strip() for t in p.get("technologies") or [] if (t or "").strip()]
            if tech:
                lines.append(f"- Technologies: {', '.join(tech)}")
    if profile.get("education"):
        lines += ["", "## Education"]
        for e in profile["education"]:
            lines.append(
                f"{e.get('credential', '')} - {e.get('institution', '')} "
                f"({e.get('start', '')} - {e.get('end') or 'Present'})".strip()
            )
    certs = [c.strip() for c in profile.get("certifications") or [] if (c or "").strip()]
    if certs:
        lines += ["", "## Certifications"] + [f"- {c}" for c in certs]
    return "\n".join(lines)


_SECTION_ORDER = [
    ("experience", "Experience"),
    ("projects", "Projects"),
    ("education", "Education"),
    ("certifications", "Certifications"),
]


def _bulletize(block: str) -> str:
    """Keep the user's lines; make loose lines read cleanly in Markdown."""
    out = []
    for line in block.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith(("- ", "* ", "• ")):
            out.append("- " + s[2:].strip())
        else:
            out.append(f"**{s}**" if not s.startswith("**") else s)
    return "\n".join(out)


def template_tailor(
    sections: dict[str, str],
    posting_title: str | None,
    company: str | None,
    matched: list[str],
    related: list[str],
    all_resume_skills: list[str],
) -> str:
    """
    Offline (stub) tailoring - no AI. Used when no free LLM is reachable so the
    demo never breaks. `sections` comes from C1 split_sections(). It:
      * keeps the name and contact line at the top,
      * replaces the summary with one aimed at this job,
      * reorders skills so the ones the job wants come first,
      * keeps experience / projects / education exactly as written (no invention).
    """
    header_lines = [l.strip() for l in sections.get("header", "").splitlines() if l.strip()]
    name = (header_lines[0] if header_lines else "Your Name").lstrip("# ").strip()
    contact = " | ".join(header_lines[1:3])

    ordered = list(dict.fromkeys(matched + related + all_resume_skills))
    target = " ".join(
        x for x in [posting_title and f"the {posting_title} role", company and f"at {company}"] if x
    )
    focus = matched[:5] or all_resume_skills[:5]
    summary = (
        f"Candidate for {target or 'this role'} with hands-on experience in "
        f"{', '.join(focus) or 'relevant technologies'}."
    )
    if sections.get("summary"):
        summary += " " + " ".join(sections["summary"].split())

    parts = [f"# {name}"]
    if contact:
        parts.append(contact)
    parts += ["", "## Summary", summary, "", "## Skills", ", ".join(ordered[:18])]
    for key, title in _SECTION_ORDER:
        if sections.get(key):
            parts += ["", f"## {title}", _bulletize(sections[key])]
    return "\n".join(parts)


def resume_honesty_check(tailored: str, original_resume: str, posting_title: str | None = None) -> dict:
    """
    Things in the tailored resume that are not in the original resume, so the
    user can check them before sending (small models sometimes ignore rule 1):
      * check_skills  - skills the original resume does not list anywhere
      * check_numbers - numbers / percentages that are not in the original resume
    A number in the job title (for example "Developer 2") is allowed, because the
    summary may name the role.
    """
    from backend.text_generation.independent.cover_letter_prompts import unsupported_numbers
    from backend.text_recognition.independent.skill_extractor import extract_skills

    have = set(extract_skills(original_resume))
    skills = [s for s in extract_skills(tailored) if s not in have]
    numbers = unsupported_numbers(tailored, original_resume, posting_title or "")
    return {"check_skills": skills, "check_numbers": numbers}


def recheck_after_edit(check: dict, edited: str) -> dict:
    """Keep only the flags that are still in the text after the user's edits."""
    from backend.text_generation.independent.cover_letter_prompts import number_keys
    from backend.text_recognition.independent.skill_extractor import extract_skills

    skills_now = set(extract_skills(edited))
    numbers_now = number_keys(edited)
    return {
        "check_skills": [s for s in check.get("check_skills") or [] if s in skills_now],
        "check_numbers": [n for n in check.get("check_numbers") or [] if n in numbers_now],
    }
