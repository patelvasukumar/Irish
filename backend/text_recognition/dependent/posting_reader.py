"""
Open a job posting link and read its text (flow step 2).

Links on Workday, Greenhouse, Lever, Ashby and SmartRecruiters are read from
the site's public JSON feed (see ats_links.py), because their pages load the
posting with JavaScript. Other links are read from the page itself.

Some job sites block bots or need a login (risk R2). In that case a clear
error is returned so the user can paste the text or upload a screenshot.
"""
from __future__ import annotations

import ipaddress
import json
import socket
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from backend.text_recognition.independent.ats_links import api_request, posting_from_json
from backend.text_recognition.independent.skill_extractor import normalize_text

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-CA,en;q=0.9",
}


MIN_POSTING_WORDS = 10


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


def _from_json_ld(soup: BeautifulSoup) -> str | None:
    """Many job boards embed a schema.org JobPosting - use it when present."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                desc = BeautifulSoup(item.get("description", ""), "html.parser").get_text("\n")
                org = (item.get("hiringOrganization") or {}).get("name", "")
                loc = item.get("jobLocation") or {}
                if isinstance(loc, list):
                    loc = loc[0] if loc else {}
                addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
                place = ", ".join(
                    x for x in [addr.get("addressLocality"), addr.get("addressRegion")] if x
                )
                return (
                    f"Job Title: {item.get('title', '')}\nCompany: {org}\n"
                    f"Location: {place}\n\n{desc}"
                )
    return None


def _from_ats(client: httpx.Client, url: str) -> dict | None:
    """Workday, Greenhouse, Lever, Ashby, SmartRecruiters: read the site's public JSON feed."""
    req = api_request(url)
    if not req:
        return None
    try:
        response = client.get(req.api_url, headers={"Accept": "application/json"})
        if response.status_code >= 400:
            return None
        board = None
        if req.board_url:
            b = client.get(req.board_url, headers={"Accept": "application/json"})
            board = b.json() if b.status_code < 400 else None
        text = posting_from_json(req, response.json(), board)
    except (httpx.HTTPError, ValueError):
        return None  # fall back to reading the page
    if not text or len(text.split()) < MIN_POSTING_WORDS:
        return None
    return {"url": url, "text": normalize_text(text), "source": req.site}


def _meta_description(soup: BeautifulSoup) -> str:
    for attrs in ({"property": "og:description"}, {"name": "description"}, {"name": "twitter:description"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def fetch_posting(url: str, timeout: float = 20.0, client: httpx.Client | None = None) -> dict:
    """Return {'url', 'text', 'source'} for a job posting link."""
    _check_public_url(url)
    own_client = client is None
    client = client or httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=timeout)
    try:
        ats = _from_ats(client, url)
        if ats:
            return ats
        try:
            response = client.get(url)
        except httpx.HTTPError as exc:
            raise PostingFetchError(f"Could not open the link: {exc}") from exc
    finally:
        if own_client:
            client.close()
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

    title = soup.title.get_text(strip=True) if soup.title else ""
    meta = _meta_description(soup)
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "svg", "form"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = normalize_text(main.get_text("\n"))
    source = "html"
    # A page that loads with JavaScript often still has a description in its <meta> tags.
    if len(text.split()) < MIN_POSTING_WORDS and len(meta.split()) >= MIN_POSTING_WORDS:
        text, source = normalize_text(meta), "meta"
    # Short pages (for example a simple notice) are still readable; only a near-empty
    # page (usually one that loads with JavaScript) is rejected.
    if len(text.split()) < MIN_POSTING_WORDS:
        raise PostingFetchError(
            "Could not read enough text from this page (it may load with JavaScript). "
            "Paste the text or upload a screenshot."
        )
    return {"url": str(response.url), "text": f"{title}\n\n{text}" if title else text, "source": source}
