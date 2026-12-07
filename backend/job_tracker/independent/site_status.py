"""
C7 - Read an application's status from the company's job site (pure functions).

After signing in, job sites such as Workday show a "My Applications" /
"Candidate Home" page with one row per application and a status word
("In Review", "Not Selected", "Offer" ...). These helpers find the row for
one job title in the page text and turn its status word into a tracker status.
No browser here - see dependent/site_checker.py.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from backend.job_tracker.independent.email_classifier import JobStatus

# Most decisive first: a row that says "Interview - not selected" is a rejection.
STATUS_PHRASES: list[tuple[JobStatus, re.Pattern]] = [
    (JobStatus.REJECTED, re.compile(
        r"\b(not selected|no longer (under consideration|being considered)|not moving forward|unsuccessful|"
        r"rejected|declined|position (has been )?filled|not proceeding|regret)\b", re.I)),
    (JobStatus.SUCCESSFUL, re.compile(r"\b(offer( extended| made| accepted)?|hired|job offer)\b", re.I)),
    (JobStatus.INTERVIEW, re.compile(
        r"\b(interview(s|ing)?( scheduled| stage| in progress)?|assessment|phone screen|screening call|"
        r"technical (test|challenge))\b", re.I)),
    (JobStatus.APPLIED, re.compile(
        r"\b(submitted|in review|under review|under consideration|application received|received|applied|"
        r"in progress|active)\b", re.I)),
]

# Links / buttons that lead to the list of your applications on a job site.
ACCOUNT_LINK = re.compile(
    r"\b(my applications?|candidate home|application status|my jobs|my account|dashboard|track (my )?applications?)\b",
    re.I,
)

ROW_WINDOW = 5  # lines after the job title that can still belong to its row

# A line naming a job ("Senior Backend Developer") starts the next application's row.
_JOB_WORD = re.compile(
    r"\b(developer|engineer|analyst|manager|designer|specialist|tester|associate|intern|co-?op|coordinator|"
    r"administrator|technician|consultant|scientist|architect|officer|assistant|representative|advisor|"
    r"clerk|operator|programmer|director|accountant|nurse|driver|teacher|writer|lead)s?\b",
    re.I,
)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", (text or "").lower()).strip()


def status_word(text: str) -> tuple[JobStatus, str] | None:
    """The tracker status for one row of text, with the words that decided it."""
    for status, pattern in STATUS_PHRASES:
        m = pattern.search(text or "")
        if m:
            return status, m.group(0)
    return None


def status_from_page(page_text: str, title: str | None) -> dict:
    """
    Find the row for `title` on a "My Applications" page and read its status.

    Returns {"status": JobStatus | None, "phrase": str | None, "row": str | None,
    "found_title": bool}. A status is only read from the job's own row, never
    guessed from another application on the same page.
    """
    raw_lines = [ln.strip() for ln in (page_text or "").splitlines() if ln.strip()]
    want = _norm(title or "")
    out: dict = {"status": None, "phrase": None, "row": None, "found_title": False}
    if not want:
        return out
    for i, raw in enumerate(raw_lines):
        line = re.sub(r"\s+", " ", raw)
        if want not in _norm(line):
            continue
        out["found_title"] = True
        # A table row: the status is on the same line as the title. The title itself
        # may contain a status-like word ("Application Support Analyst"): ignore it.
        same = status_word(_without(line, title or ""))
        if same:
            out.update(status=same[0], phrase=same[1], row=line[:300])
            return out
        # A card: the status is on one of the next lines, before the next application starts.
        row: list[str] = [line]
        for nxt_raw in raw_lines[i + 1: i + 1 + ROW_WINDOW]:
            nxt = re.sub(r"\s+", " ", nxt_raw)
            if "\t" in nxt_raw or (_looks_like_title(nxt) and status_word(nxt) is None):
                break  # another table row, or the next job's title
            row.append(nxt)
        found = status_word(" · ".join(row[1:]))
        if found:
            out.update(status=found[0], phrase=found[1], row=" · ".join(row)[:300])
            return out
    return out


def _without(line: str, title: str) -> str:
    return re.sub(re.escape(title), " ", line, flags=re.I) if title else line


def _looks_like_title(line: str) -> bool:
    """A short line that names a job ("Senior Backend Developer"), not a place or a date."""
    return len(line.split()) <= 10 and bool(_JOB_WORD.search(line)) and not re.search(r"\d{4}|\d+/\d+", line)


def candidate_home_url(job_url: str | None) -> str | None:
    """
    Workday: the signed-in "Candidate Home" page of the same career site, e.g.
    https://maple.wd3.myworkdayjobs.com/en-US/External/job/Ottawa/Dev_R1 ->
    https://maple.wd3.myworkdayjobs.com/en-US/External/userHome
    Other sites: None (the checker looks for a "My applications" link instead).
    """
    if not job_url:
        return None
    u = urlparse(job_url)
    host = (u.hostname or "").lower()
    if not host.endswith("myworkdayjobs.com"):
        return None
    parts = [p for p in u.path.split("/") if p]
    if parts and re.fullmatch(r"[a-z]{2}-[A-Z]{2}", parts[0]):
        lang, parts = parts[0], parts[1:]
    else:
        lang = ""
    if not parts:
        return None
    site = parts[0]
    path = "/".join(p for p in (lang, site, "userHome") if p)
    return f"{u.scheme or 'https'}://{u.netloc}/{path}"
