"""C2 - prompt and offline template for the follow-up email (pure functions)."""
from __future__ import annotations

import re

FOLLOW_UP_SYSTEM = (
    "You write short, polite follow-up emails for Canadian students and new graduates who applied for a job "
    "and have not heard back. Rules:\n"
    "1. Use ONLY facts given to you. NEVER invent experience, skills, numbers, names or dates.\n"
    "2. Keep it to 80-140 words: thank them, restate interest in the exact job title and company, "
    "add ONE short reason the candidate fits (from the resume), and ask politely about the next steps.\n"
    "3. Friendly and professional. Do not sound pushy, do not apologise, do not ask why there was no reply.\n"
    "4. Format exactly: first line 'Subject: ...', a blank line, then the email starting with "
    "'Dear Hiring Manager,' and ending with 'Best regards,' and the candidate's name and contact line.\n"
    "5. Plain text only. No Markdown. No commentary before or after the email."
)


def build_follow_up_prompt(
    title: str,
    company: str,
    applied_on: str,
    days_since: int,
    resume_text: str,
    posting_text: str,
    matched: list[str],
    follow_up_number: int = 1,
    extra_instructions: str = "",
) -> str:
    second = (
        "This is the candidate's SECOND follow-up: keep it even shorter (under 90 words) and very polite."
        if follow_up_number > 1 else ""
    )
    return f"""JOB: {title} at {company}
APPLIED ON: {applied_on} ({days_since} days ago)

JOB POSTING:
\"\"\"
{(posting_text or 'not available')[:4000]}
\"\"\"

CANDIDATE RESUME:
\"\"\"
{(resume_text or 'not available')[:6000]}
\"\"\"

Skills the candidate has that the job wants: {', '.join(matched) or 'not known'}
{second}
{('EXTRA INSTRUCTIONS FROM THE USER: ' + extra_instructions) if extra_instructions else ''}

Write the follow-up email now."""


def parse_email(raw: str, fallback_subject: str) -> tuple[str, str]:
    """Split 'Subject: ...' from the body and strip Markdown / chatter."""
    text = (raw or "").strip()
    text = re.sub(r"^(?:sure[,!.]?\s*)?here(?:'s| is) (?:your|the|a) [^\n]*?:\s*\n", "", text, flags=re.I)
    text = re.sub(r"^```[a-z]*\s*|\s*```$", "", text.strip())
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    subject = fallback_subject
    m = re.match(r"^\s*subject\s*:\s*(.+?)\s*(?:\n|$)", text, flags=re.I)
    if m:
        subject = m.group(1).strip().strip('"')
        text = text[m.end():]
    return subject, re.sub(r"\n{3,}", "\n\n", text).strip()


def default_subject(title: str, company: str) -> str:
    return f"Following up on my application: {title}" + (f" at {company}" if company else "")


def template_follow_up(
    name: str,
    contact: str,
    title: str,
    company: str,
    applied_on: str,
    matched: list[str],
    follow_up_number: int = 1,
) -> tuple[str, str]:
    """Offline (stub) follow-up email - no AI. Uses only the facts it is given."""
    at = f" at {company}" if company else ""
    fit = (
        f" I am still very interested in this role, and my experience with {', '.join(matched[:3])} "
        "matches what the team is looking for."
        if matched else " I am still very interested in this role and would be glad to contribute to the team."
    )
    if follow_up_number > 1:
        body_main = (
            f"I wanted to check in once more about my application for the {title} position{at}, "
            f"submitted on {applied_on}. I remain very interested and would welcome any update on the next steps."
        )
    else:
        body_main = (
            f"Thank you again for considering my application for the {title} position{at}, "
            f"which I submitted on {applied_on}.{fit} "
            "Could you let me know if there is any update on the next steps? I would be happy to share "
            "anything else that would help."
        )
    sign = "\n".join(x for x in (name, contact) if x)
    body = f"Dear Hiring Manager,\n\n{body_main}\n\nThank you for your time.\n\nBest regards,\n{sign}"
    return default_subject(title, company), body
