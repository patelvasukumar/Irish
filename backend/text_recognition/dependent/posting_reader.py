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
import logging
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from backend.text_recognition.independent.ats_links import api_request, posting_from_json
from backend.text_recognition.independent.skill_extractor import normalize_text

log = logging.getLogger("irish.posting_reader")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-CA,en;q=0.9",
}


# Some job sites (Workday's bot protection) answer 429 to a browser-like User-Agent sent
# from a program, but 200 to a plain one (bug report 2026-12-01): one retry uses this.
_PLAIN_HEADERS = {"User-Agent": "Irish-job-posting-reader/1.0", "Accept-Language": "en-CA,en;q=0.9"}
_BLOCKED = (403, 429, 503)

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


def _from_ats(client: httpx.Client, url: str) -> dict | None:
    """Workday, Greenhouse, Lever, Ashby, SmartRecruiters: read the site's public JSON feed."""
    req = api_request(url)
    if not req:
        return None
    try:
        response = client.get(req.api_url, headers={"Accept": "application/json"})
        if response.status_code in _BLOCKED:
            response = client.get(req.api_url, headers={**_PLAIN_HEADERS, "Accept": "application/json"})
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


DEMO_SITE_DIR = Path(__file__).resolve().parents[2] / "demo_site"
DEMO_SITE_PATH = "/demo-site/"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def demo_site_file(url: str) -> Path | None:
    """
    http://127.0.0.1:8000/demo-site/index.html -> backend/demo_site/index.html

    The demo test website (C8 sign-in demo) is served by our own backend, so its
    link is read from the file instead of over the network. Only .html files in
    that folder are allowed; every other local address is still refused.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in _LOCAL_HOSTS:
        return None
    if not parsed.path.startswith(DEMO_SITE_PATH):
        return None
    name = parsed.path[len(DEMO_SITE_PATH):] or "index.html"
    candidate = (DEMO_SITE_DIR / name).resolve()
    if candidate.parent != DEMO_SITE_DIR.resolve() or candidate.suffix != ".html" or not candidate.is_file():
        return None
    return candidate


def _get_page(client: httpx.Client, url: str) -> httpx.Response:
    """
    Open the posting page. Redirects are followed by hand so every hop is checked
    against the private-address rule, not only the first URL (a redirect could
    point at a local address). The first URL is checked before this is called.
    """
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        response = client.get(current, follow_redirects=False)
        if response.status_code in _BLOCKED:
            response = client.get(current, follow_redirects=False, headers=_PLAIN_HEADERS)
        if not response.is_redirect:
            return response
        current = urljoin(current, response.headers.get("location", ""))
        _check_public_url(current)
    raise PostingFetchError("The link redirects too many times.")


def _read_in_browser(url: str) -> dict | None:
    """
    Flow step 2: open the link in a real (invisible) browser with Playwright and read the
    page after its scripts ran. None when no browser can be used or it reads nothing.
    """
    from backend.text_recognition.dependent.page_renderer import RenderUnavailable, render_page
    from configuration.settings import settings

    try:
        final_url, html = render_page(url, _check_public_url, channel=settings.apply_browser_channel)
        out = parse_posting_html(html, final_url)
    except (RenderUnavailable, PostingFetchError) as exc:
        log.info("Reading %s in the browser did not work: %s", url, exc)
        return None
    if re.search(r"<input[^>]+type=[\"']?password", html, re.I) and len(out["text"].split()) < 150:
        log.info("Reading %s in the browser gave a sign-in page, not the posting.", url)
        return None  # a login wall is not a job posting (risk R2: paste the text instead)
    return {**out, "source": "browser"}


def fetch_posting(url: str, timeout: float = 20.0, client: httpx.Client | None = None,
                  browser: bool | None = None) -> dict:
    """
    Return {'url', 'text', 'source'} for a job posting link.

    `browser`: when the page is built with JavaScript or the site blocks the plain request,
    read it in a real browser (Playwright). Default: on when POSTING_BROWSER is true and the
    reader makes its own HTTP client (tests that pass a fake client never start a browser).
    """
    demo = demo_site_file(url)
    if demo is not None:
        return parse_posting_html(demo.read_text(encoding="utf-8"), url)
    _check_public_url(url)
    if browser is None:
        from configuration.settings import settings

        browser = client is None and settings.posting_browser
    try:
        return _fetch_plain(url, timeout, client)
    except PostingFetchError as exc:
        if browser and getattr(exc, "browser_may_help", False):
            read = _read_in_browser(url)
            if read:
                return read
        raise


def _fetch_plain(url: str, timeout: float, client: httpx.Client | None) -> dict:
    """The fast way: the site's JSON feed, else the page's HTML from a plain HTTP request."""
    own_client = client is None
    client = client or httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=timeout)
    try:
        ats = _from_ats(client, url)
        if ats:
            return ats
        try:
            response = _get_page(client, url)
        except httpx.HTTPError as exc:
            raise _maybe_browser(PostingFetchError(f"Could not open the link: {exc}")) from exc
    finally:
        if own_client:
            client.close()
    if response.status_code in (401, 403, 429, 503):
        # Risk R2: bot protection, too many requests or a login page.
        raise _maybe_browser(PostingFetchError(
            f"The job site blocked the request or needs a login (HTTP {response.status_code}). "
            "Paste the text or upload a screenshot."
        ))
    if response.status_code == 404:
        raise PostingFetchError("The job site says this posting does not exist (HTTP 404). "
                                "It may be closed; check the link, or paste the text.")
    if response.status_code >= 400:
        raise PostingFetchError(f"The job site returned HTTP {response.status_code}. "
                                "Paste the text or upload a screenshot.")
    try:
        return parse_posting_html(response.text, str(response.url))
    except PostingFetchError as exc:
        raise _maybe_browser(exc) from None  # a page built with JavaScript


def _maybe_browser(exc: PostingFetchError) -> PostingFetchError:
    """Mark an error that a real browser might get past (JavaScript page, bot protection)."""
    exc.browser_may_help = True
    return exc


def parse_posting_html(html: str, url: str) -> dict:
    """The text of a job posting page: schema.org JobPosting first, then the page text, then its description."""
    soup = BeautifulSoup(html, "html.parser")
    structured = _from_json_ld(soup)
    if structured:
        return {"url": url, "text": normalize_text(structured), "source": "json-ld"}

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
    return {"url": url, "text": f"{title}\n\n{text}" if title else text, "source": source}
