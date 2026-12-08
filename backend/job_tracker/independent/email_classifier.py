"""
C7 - Decide if an email is about a job application and which status it means.

Rules first (fast, private, no data leaves the laptop). It only needs the
subject, sender and a short snippet (risk R9). When the rules are not sure,
dependent/email_sorter.py asks the text generation model (C2) to decide.
"""
from __future__ import annotations

import re
from enum import Enum


class JobStatus(str, Enum):
    APPLIED = "Applied"
    INTERVIEW = "Interview in progress"
    REJECTED = "Rejected"
    SUCCESSFUL = "Successful"


# English and French (jobs in Canada: employers in Quebec write in French). ["'’] covers
# both apostrophes ("n'a" and "n’a"); accents are written as they appear in the emails.
_RULES: list[tuple[JobStatus, list[str]]] = [
    (JobStatus.SUCCESSFUL, [
        r"\boffer letter\b", r"\bpleased to offer\b", r"\bjob offer\b", r"\boffer of employment\b",
        r"\bwelcome (to|aboard)\b", r"\bcongratulations\b.*\b(offer|position|role)\b",
        r"\blettre d['’]offre\b", r"\boffre d['’]embauche\b", r"\b(heureux|heureuse|plaisir) de vous offrir\b",
        r"\bbienvenue dans l['’][ée]quipe\b", r"\bf[ée]licitations\b.*\b(offre|poste)\b",
    ]),
    (JobStatus.REJECTED, [
        r"\bunfortunately\b", r"\bnot (be )?mov(e|ing) forward\b", r"\bother candidates\b",
        r"\bnot been selected\b", r"\bnot selected\b", r"\bregret to inform\b",
        r"\bposition has been filled\b", r"\bdecided to pursue\b", r"\bwill not be proceeding\b",
        r"\bmalheureusement\b", r"\bregret de vous informer\b", r"\bpas (été )?retenue?s?\b",
        r"\bd['’]autres candidat(e|ure)?s\b", r"\bposte (a été|est) (comblé|pourvu)\b",
        r"\bne (pas )?donner suite\b", r"\bne donnerons pas suite\b",
    ]),
    (JobStatus.INTERVIEW, [
        r"\binterview\b", r"\bschedule (a )?(call|time|meeting)\b", r"\bphone screen\b",
        r"\bnext steps?\b", r"\bassessment\b", r"\bcoding challenge\b", r"\bavailability\b",
        r"\bentrevue\b", r"\bentretien\b", r"\bprochaines? [ée]tapes?\b", r"\bvos disponibilit[ée]s\b",
    ]),
    (JobStatus.APPLIED, [
        r"\bthank you for (applying|your application|your interest)\b", r"\bapplication (has been )?received\b",
        r"\bwe (have )?received your application\b", r"\bapplication submitted\b",
        r"\bsuccessfully applied\b", r"\bapplication confirmation\b", r"\byour application was sent\b",
        r"\bmerci (d['’]avoir postul[ée]|pour votre candidature|de votre int[ée]r[eê]t)\b",
        r"\b(avons|a) (bien )?re[çc]u votre candidature\b", r"\bcandidature (a bien été )?re[çc]ue\b",
        r"\baccus[ée] de r[ée]ception\b",
    ]),
]

_JOB_HINTS = re.compile(
    r"(?i)\b(application|applied|applying|candidate|position|role|recruit|recruiter|hiring|"
    r"interview|offer|talent acquisition|career|job|"
    # French: singular words only, so job alerts ("nouveaux emplois", "offres d'emploi") stay out
    r"candidature|postul[ée]e?|poste|recrutement|entrevue|entretien)\b"
)
_ATS_SENDERS = re.compile(
    r"(?i)(workday|myworkday|greenhouse|lever\.co|smartrecruiters|icims|taleo|successfactors|"
    r"jobvite|ashbyhq|bamboohr|indeed|linkedin|workable|recruit|talent|careers?|carrieres?|emplois?@|hr@|rh@|jobs@)"
)

# Order matters: a status can only move "forward" automatically.
STATUS_RANK = {JobStatus.APPLIED: 0, JobStatus.INTERVIEW: 1, JobStatus.REJECTED: 2, JobStatus.SUCCESSFUL: 2}


def classify_email(subject: str, sender: str, snippet: str = "") -> dict:
    """
    Return {'is_job': bool, 'status': JobStatus|None, 'confidence': 0..1, 'reason': str,
    'signals': int}. 'signals' counts job words + a hiring-system sender; with 0 the email
    is private and is never sent to the AI model (risk R9).
    """
    text = f"{subject}\n{snippet}"
    sender_hit = bool(_ATS_SENDERS.search(sender or ""))
    hint_hits = len(_JOB_HINTS.findall(text))
    signals = hint_hits + int(sender_hit)
    for status, patterns in _RULES:
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                # "Unfortunately" alone in a non-job email is not a rejection.
                if not (sender_hit or hint_hits):
                    continue
                confidence = min(1.0, 0.55 + 0.2 * sender_hit + 0.05 * hint_hits)
                return {"is_job": True, "status": status, "confidence": round(confidence, 2),
                        "reason": f"matched '{pattern}'", "signals": signals}
    if sender_hit and hint_hits:
        return {"is_job": True, "status": None, "confidence": 0.5, "reason": "job sender, no clear status",
                "signals": signals}
    return {"is_job": False, "status": None, "confidence": 0.0,
            "reason": "job words but no clear match" if signals else "no job signals", "signals": signals}


_ATS_DOMAINS = {"myworkday", "workday", "greenhouse", "lever", "icims", "smartrecruiters", "ashbyhq",
                "successfactors", "taleo", "jobvite", "bamboohr", "workable"}
# Job boards send mail about jobs at OTHER companies: their own name is never the employer.
_JOB_BOARDS = {"linkedin", "indeed", "glassdoor", "ziprecruiter", "monster", "jobbank", "workopolis",
               "simplyhired", "eluta", "talent", "wellfound"}
_EMPLOYER_IN_SUBJECT = re.compile(
    r"(?:sent to|viewed by|submitted to|received by|from|at|with|chez)\s+"
    r"([A-Z][\w&.'’-]*(?:\s+(?:[A-Z][\w&.'’-]*|&|and|of))*)"
)
_MAIL_DOMAINS = {"gmail", "outlook", "hotmail", "yahoo", "live", "icloud", "proton", "protonmail"}
_NO_NAME = re.compile(r"(?i)^(no-?reply|do-?not-?reply|notifications?|jobs|careers|talent|recruiting|hr|info)$")


def company_from_job_board(subject: str) -> str | None:
    """'Your application was sent to Maple Software' (LinkedIn) -> 'Maple Software'."""
    m = _EMPLOYER_IN_SUBJECT.search(subject or "")
    if not m:
        return None
    name = re.sub(r"(?i)\s+(for|-|–)\s.*$", "", m.group(1)).strip(" .,-")
    return name if name.lower() not in _JOB_BOARDS else None


def is_job_board(sender: str) -> bool:
    addr = re.search(r"@([\w-]+)\.", sender or "")
    return bool(addr) and addr.group(1).lower() in _JOB_BOARDS


def guess_company_from_sender(sender: str, subject: str = "") -> str | None:
    """
    'Shopify Careers <no-reply@shopify.com>'           -> 'Shopify'
    'Maple Software @ Workday <maple@myworkday.com>'   -> 'Maple Software'
    'Workday <maple@myworkday.com>'                    -> 'Maple'  (the Workday tenant)
    'LinkedIn <jobs-noreply@linkedin.com>' + subject   -> the company named in the subject
    """
    if is_job_board(sender):
        return company_from_job_board(subject)
    addr = re.search(r"([\w.+-]+)@([\w-]+)\.", sender or "")
    if addr and addr.group(2).lower() in _MAIL_DOMAINS:
        return None  # a person writing from a personal mailbox: the name is not a company
    name = re.match(r"\s*\"?([^\"<]+?)\"?\s*<", sender or "")
    if name:
        cleaned = re.sub(r"(?i)\s*@\s*(workday|greenhouse|lever|icims|smartrecruiters)\b.*$", "", name.group(1))
        cleaned = re.sub(r"(?i)\b(careers?|recruiting|recruitment|talent( acquisition)?|hr|jobs|team|no-?reply)\b", "", cleaned)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
        if cleaned and cleaned.lower() not in _ATS_DOMAINS:
            return cleaned
    if not addr:
        return None
    local, domain = addr.group(1), addr.group(2).lower()
    if domain in _ATS_DOMAINS:
        # Workday mail comes from <tenant>@myworkday.com: the tenant is the company.
        return local.capitalize() if not _NO_NAME.match(local) else None
    return domain.capitalize()


_COMPANY_SUFFIX = re.compile(
    r"(?i)\b(inc|incorporated|ltd|limited|llc|llp|corp|corporation|co|company|canada|group|holdings|technologies)\b\.?"
)


def company_key(name: str | None) -> str:
    """'Maple Software Inc.' / 'maple-software' -> 'maple software' (for comparing names)."""
    key = _COMPANY_SUFFIX.sub(" ", (name or "").lower())
    key = re.sub(r"[^a-z0-9]+", " ", key)
    return " ".join(key.split())


def same_company(a: str | None, b: str | None) -> bool:
    """Same company even when one name is shorter: 'Maple' and 'Maple Software Inc.'."""
    ka, kb = company_key(a), company_key(b)
    if not ka or not kb:
        return False
    if ka == kb or ka.replace(" ", "") == kb.replace(" ", ""):
        return True
    short, long_ = sorted((ka, kb), key=len)
    return long_.startswith(short + " ")


_TITLE_PATTERNS = [
    r"(?i)\binterview (?:with|at) .+? [-:\u2013|] (?P<t>.+?)$",
    r"(?i)\bapplying (?:to|for) (?:the )?(?:position of )?(?P<t>.+?)(?: position| role| job)?(?: at | with | - |$)",
    r"(?i)\bapplication (?:for|to) (?:the )?(?:position of )?(?P<t>.+?)(?: position| role| job)?(?: at | with | - |$)",
    r"(?i)\binterview(?: invitation| request)?(?: for)?\s*[-:\u2013]\s*(?P<t>.+?)(?: at | with | - |$)",
    r"(?i)^(?P<t>.+?)\s*[-:\u2013|]\s*(?:your )?application\b",
    r"(?i)\bfor (?:the )?(?P<t>[\w /&+#.-]{3,80}?) (?:position|role)\b",
]


def title_from_subject(subject: str) -> str | None:
    """'Thank you for applying to Junior Developer at Maple' -> 'Junior Developer'."""
    for pattern in _TITLE_PATTERNS:
        m = re.search(pattern, subject or "")
        if m:
            title = re.sub(r"(?i)[,\s]*\(?(?:req(?:uisition)?|job)?\s*(?:id)?\s*#?\s*[A-Z]{0,4}-?\d{3,}\)?\s*$", "", m.group("t"))
            title = title.strip(" -:!.,'\"")
            if 2 < len(title) <= 100 and not re.search(r"(?i)\b(your|our|we|thank)\b", title):
                return title
    return None


def email_link(imap_host: str | None, message_id: str | None) -> str | None:
    """A link that opens this email in the web mailbox (Gmail searches by Message-ID)."""
    from urllib.parse import quote

    if not message_id:
        return None
    mid = message_id.strip().strip("<>")
    if "gmail" in (imap_host or "").lower() or "google" in (imap_host or "").lower():
        return f"https://mail.google.com/mail/u/0/#search/rfc822msgid%3A{quote(mid, safe='')}"
    return None


def should_auto_update(current: str | None, new: JobStatus) -> bool:
    """The agent only moves a status forward; the user can always change it by hand."""
    if current is None:
        return True
    try:
        return STATUS_RANK[new] > STATUS_RANK[JobStatus(current)]
    except ValueError:
        return True
