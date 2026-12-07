"""
Open a job posting link and read its text (flow step 2).

Some job sites block bots or need a login (risk R2). In that case a clear
error is returned so the user can paste the text or upload a screenshot.
"""
from __future__ import annotations

import ipaddress
import json
import socket
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from backend.text_recognition.independent.skill_extractor import normalize_text

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-CA,en;q=0.9",
}


MIN_POSTING_WORDS = 10
MAX_REDIRECTS = 5


class PostingFetchError(Exception):
    pass


def _check_public_url(url: str) -> None:
    """Block non-http schemes and private/local addresses (SSRF guard)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise PostingFetchError("Only http(s) links are supported.")
    try:
        for info in socket.getaddrinfo(parsed.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise PostingFetchError("Links to private or local addresses are not allowed.")
    except socket.gaierror as exc:
        raise PostingFetchError(f"Could not resolve host: {parsed.hostname}") from exc


def _is_job_posting(value) -> bool:
    types = value if isinstance(value, list) else [value]
    return "JobPosting" in types


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_as_text(v) for v in value)
    return ""


def _org_name(value) -> str:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        return _as_text(value.get("name"))
    return _as_text(value)


def _from_json_ld(soup: BeautifulSoup) -> str | None:
    """Many job boards embed a schema.org JobPosting - use it when present."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and _is_job_posting(item.get("@type")):
                desc = BeautifulSoup(_as_text(item.get("description")), "html.parser").get_text("\n")
                org = _org_name(item.get("hiringOrganization"))
                loc = item.get("jobLocation") or {}
                if isinstance(loc, list):
                    loc = loc[0] if loc else {}
                addr = loc.get("address") if isinstance(loc, dict) else None
                addr = addr if isinstance(addr, dict) else {}
                place = ", ".join(
                    x for x in [addr.get("addressLocality"), addr.get("addressRegion")] if x
                )
                return (
                    f"Job Title: {item.get('title', '')}\nCompany: {org}\n"
                    f"Location: {place}\n\n{desc}"
                )
    return None


def fetch_posting(url: str, timeout: float = 20.0) -> dict:
    """Return {'url', 'text', 'source'} for a job posting link."""
    try:
        # Follow redirects by hand so every hop is checked against the private-address
        # rule, not only the first URL (a redirect could point at a local address).
        with httpx.Client(headers=_HEADERS, follow_redirects=False, timeout=timeout) as client:
            current = url
            for _ in range(MAX_REDIRECTS + 1):
                _check_public_url(current)
                response = client.get(current)
                if not response.is_redirect:
                    break
                current = urljoin(current, response.headers.get("location", ""))
            else:
                raise PostingFetchError("The link redirects too many times.")
    except httpx.HTTPError as exc:
        raise PostingFetchError(f"Could not open the link: {exc}") from exc
    if response.status_code in (401, 403):
        raise PostingFetchError(
            "The job site blocked the request or needs a login. Paste the text or upload a screenshot."
        )
    if response.status_code >= 400:
        raise PostingFetchError(f"The job site returned HTTP {response.status_code}.")

    soup = BeautifulSoup(response.text, "html.parser")
    structured = _from_json_ld(soup)
    if structured:
        return {"url": str(response.url), "text": normalize_text(structured), "source": "json-ld"}

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "svg", "form"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = normalize_text(main.get_text("\n"))
    # Short pages (for example a simple notice) are still readable; only a near-empty
    # page (usually one that loads with JavaScript) is rejected.
    if len(text.split()) < MIN_POSTING_WORDS:
        raise PostingFetchError(
            "Could not read enough text from this page (it may load with JavaScript). "
            "Paste the text or upload a screenshot."
        )
    title = soup.title.get_text(strip=True) if soup.title else ""
    return {"url": str(response.url), "text": f"{title}\n\n{text}" if title else text, "source": "html"}
