"""
C1 - Job posting links on applicant tracking systems (ATS).

Many companies post jobs on Workday, Greenhouse, Lever, Ashby or
SmartRecruiters. Their pages load the posting with JavaScript, so reading
the HTML gives almost no text. Each of these sites also has a public JSON
feed for the same posting (no login, no key). This file only:

  * turns a posting link into the address of that JSON feed (api_request), and
  * turns the JSON answer into posting text (posting_from_json).

It does not open any link itself (posting_reader.py does), so it can be
tested on its own.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class AtsRequest:
    site: str                 # workday | greenhouse | lever | ashby | smartrecruiters
    api_url: str              # JSON address to GET
    company_hint: str         # company name guessed from the link
    job_id: str | None = None # used when the feed lists many jobs (Ashby)
    board_url: str | None = None  # Greenhouse: board details (company name)


_LOCALE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")


def _pretty(slug: str) -> str:
    """'maple-software' -> 'Maple Software'."""
    words = re.split(r"[-_]+", slug or "")
    return " ".join(w if w.isupper() else w.capitalize() for w in words if w)


def api_request(url: str) -> AtsRequest | None:
    """The JSON feed for a known ATS posting link, or None for any other link."""
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]

    # Workday: https://{tenant}.wd3.myworkdayjobs.com/en-US/{site}/job/{location}/{title}_{JR123}
    if host.endswith(".myworkdayjobs.com") or host.endswith(".myworkdaysite.com"):
        if "job" not in parts:
            return None
        i = parts.index("job")
        before = [p for p in parts[:i] if not _LOCALE.match(p)]
        if not before:
            return None
        tenant = host.split(".")[0]
        site = before[-1]
        rest = "/".join(parts[i:])
        return AtsRequest("workday", f"https://{host}/wday/cxs/{tenant}/{site}/{rest}", _pretty(tenant))

    # Greenhouse: boards.greenhouse.io/{board}/jobs/{id} or job-boards.greenhouse.io/{board}/jobs/{id}
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"):
        if len(parts) >= 3 and parts[1] == "jobs" and parts[2].isdigit():
            board, job_id = parts[0], parts[2]
            api = "https://boards-api.greenhouse.io/v1/boards"
            return AtsRequest("greenhouse", f"{api}/{board}/jobs/{job_id}", _pretty(board),
                              board_url=f"{api}/{board}")
        return None

    # Lever: jobs.lever.co/{company}/{uuid} (EU: jobs.eu.lever.co)
    if host in ("jobs.lever.co", "jobs.eu.lever.co"):
        if len(parts) >= 2:
            api_host = "api.eu.lever.co" if ".eu." in host else "api.lever.co"
            return AtsRequest("lever", f"https://{api_host}/v0/postings/{parts[0]}/{parts[1]}", _pretty(parts[0]))
        return None

    # Ashby: jobs.ashbyhq.com/{board}/{uuid} - the feed lists the whole board
    if host == "jobs.ashbyhq.com":
        if len(parts) >= 2:
            return AtsRequest("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{parts[0]}",
                              _pretty(parts[0]), job_id=parts[1])
        return None

    # SmartRecruiters: jobs.smartrecruiters.com/{Company}/{postingId}-{title}
    if host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        if len(parts) >= 2:
            posting_id = parts[1].split("-")[0]
            if posting_id.isdigit():
                return AtsRequest("smartrecruiters",
                                  f"https://api.smartrecruiters.com/v1/companies/{parts[0]}/postings/{posting_id}",
                                  _pretty(parts[0]))
        return None
    return None


def html_to_text(value: str | None) -> str:
    """HTML (sometimes escaped twice, as Greenhouse does) -> plain text with line breaks."""
    raw = html.unescape(value or "")
    return BeautifulSoup(raw, "html.parser").get_text("\n")


def _format(title: str | None, company: str | None, location: str | None, body: str) -> str:
    return f"Job Title: {title or ''}\nCompany: {company or ''}\nLocation: {location or ''}\n\n{body.strip()}"


def posting_from_json(req: AtsRequest, data: dict | list, board: dict | None = None) -> str | None:
    """Posting text in the same 'Job Title / Company / Location' form the skill finder reads."""
    if req.site == "workday" and isinstance(data, dict):
        info = data.get("jobPostingInfo") or {}
        if not info:
            return None
        company = (data.get("hiringOrganization") or {}).get("name") or req.company_hint
        location = info.get("location") or ", ".join(info.get("additionalLocations") or [])
        return _format(info.get("title"), company, location, html_to_text(info.get("jobDescription")))

    if req.site == "greenhouse" and isinstance(data, dict):
        if not data.get("title"):
            return None
        company = data.get("company_name") or (board or {}).get("name") or req.company_hint
        location = (data.get("location") or {}).get("name")
        return _format(data["title"], company, location, html_to_text(data.get("content")))

    if req.site == "lever" and isinstance(data, dict):
        if not data.get("text"):
            return None
        sections = [data.get("descriptionPlain") or html_to_text(data.get("description"))]
        for lst in data.get("lists") or []:
            sections.append(f"{lst.get('text', '')}\n{html_to_text(lst.get('content'))}")
        sections.append(data.get("additionalPlain") or html_to_text(data.get("additional")))
        location = (data.get("categories") or {}).get("location")
        return _format(data["text"], req.company_hint, location, "\n\n".join(s for s in sections if s))

    if req.site == "ashby" and isinstance(data, dict):
        job = next((j for j in data.get("jobs") or [] if j.get("id") == req.job_id), None)
        if not job:
            return None
        address = ((job.get("address") or {}).get("postalAddress") or {})
        location = ", ".join(x for x in (address.get("addressLocality"), address.get("addressRegion")) if x)
        body = job.get("descriptionPlain") or html_to_text(job.get("descriptionHtml"))
        return _format(job.get("title"), req.company_hint, location or job.get("location"), body)

    if req.site == "smartrecruiters" and isinstance(data, dict):
        if not data.get("name"):
            return None
        company = (data.get("company") or {}).get("name") or req.company_hint
        loc = data.get("location") or {}
        location = ", ".join(x for x in (loc.get("city"), loc.get("region")) if x)
        sections = (data.get("jobAd") or {}).get("sections") or {}
        parts = []
        for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
            sec = sections.get(key) or {}
            if sec.get("text"):
                parts.append(f"{sec.get('title') or ''}\n{html_to_text(sec['text'])}")
        return _format(data["name"], company, location, "\n\n".join(parts))
    return None
