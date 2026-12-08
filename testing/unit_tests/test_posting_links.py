"""C1 - reading job posting links from Workday, Greenhouse, Lever, Ashby and SmartRecruiters."""
import json

import httpx
import pytest

from backend.text_recognition.dependent import posting_reader
from backend.text_recognition.independent.ats_links import api_request, posting_from_json
from backend.text_recognition.independent.skill_extractor import analyse_document

DESC = ("<p>Build web apps with <b>React</b>, TypeScript and Python. Work with PostgreSQL, Docker and Git "
        "in an Agile team. You will write unit tests and REST APIs.</p>")


# ---- link -> JSON feed (pure) -------------------------------------------------
def test_workday_link_becomes_the_cxs_feed():
    r = api_request("https://maple.wd3.myworkdayjobs.com/en-US/MapleCareers/job/Ottawa-ON/Junior-Developer_JR-1042")
    assert r.site == "workday" and r.company_hint == "Maple"
    assert r.api_url == "https://maple.wd3.myworkdayjobs.com/wday/cxs/maple/MapleCareers/job/Ottawa-ON/Junior-Developer_JR-1042"
    # no locale segment
    r = api_request("https://maple.wd3.myworkdayjobs.com/MapleCareers/job/Ottawa-ON/Dev_JR1")
    assert r.api_url.endswith("/wday/cxs/maple/MapleCareers/job/Ottawa-ON/Dev_JR1")
    assert api_request("https://maple.wd3.myworkdayjobs.com/en-US/MapleCareers") is None  # list page, not a job


def test_other_ats_links():
    g = api_request("https://job-boards.greenhouse.io/maple-software/jobs/4012345")
    assert g.api_url == "https://boards-api.greenhouse.io/v1/boards/maple-software/jobs/4012345"
    assert g.company_hint == "Maple Software"
    lv = api_request("https://jobs.lever.co/maple/0f3a2b1c-1111-2222-3333-444455556666")
    assert lv.api_url == "https://api.lever.co/v0/postings/maple/0f3a2b1c-1111-2222-3333-444455556666"
    assert api_request("https://jobs.eu.lever.co/maple/abc").api_url.startswith("https://api.eu.lever.co/")
    a = api_request("https://jobs.ashbyhq.com/maple/7458d4e9-da2e")
    assert a.api_url == "https://api.ashbyhq.com/posting-api/job-board/maple" and a.job_id == "7458d4e9-da2e"
    s = api_request("https://jobs.smartrecruiters.com/MapleSoftware/744000012345-junior-developer")
    assert s.api_url == "https://api.smartrecruiters.com/v1/companies/MapleSoftware/postings/744000012345"
    assert api_request("https://www.indeed.com/viewjob?jk=1") is None


# ---- JSON -> posting text (pure) ----------------------------------------------
def test_feeds_become_posting_text_the_skill_finder_reads():
    wd = api_request("https://maple.wd3.myworkdayjobs.com/en-US/MapleCareers/job/Ottawa-ON/Junior-Developer_JR-1042")
    text = posting_from_json(wd, {"jobPostingInfo": {"title": "Junior Developer", "location": "Ottawa, ON",
                                                     "jobDescription": DESC},
                                  "hiringOrganization": {"name": "Maple Software Inc."}})
    doc = analyse_document(text, "posting")
    assert doc["title"] == "Junior Developer" and doc["company"] == "Maple Software Inc."
    assert doc["location"] == {"city": "Ottawa", "province": "Ontario"}
    assert {"React", "TypeScript", "Python", "PostgreSQL", "Docker"} <= set(doc["skills"])

    gh = api_request("https://boards.greenhouse.io/maple/jobs/1")
    escaped = DESC.replace("<", "&lt;").replace(">", "&gt;")  # Greenhouse escapes the HTML
    text = posting_from_json(gh, {"title": "Backend Developer", "location": {"name": "Toronto, ON"},
                                  "content": escaped}, board={"name": "Maple Software"})
    assert "Company: Maple Software" in text and "<p>" not in text and "React" in text

    lv = api_request("https://jobs.lever.co/maple/abc")
    text = posting_from_json(lv, {"text": "QA Analyst", "categories": {"location": "Vancouver, BC"},
                                  "descriptionPlain": "Test our apps.",
                                  "lists": [{"text": "Requirements", "content": "<li>SQL</li><li>Agile</li>"}]})
    assert "Requirements\nSQL" in text and "Location: Vancouver, BC" in text

    ash = api_request("https://jobs.ashbyhq.com/maple/job-2")
    feed = {"jobs": [{"id": "job-1", "title": "Other"},
                     {"id": "job-2", "title": "Data Analyst", "descriptionPlain": "SQL and Excel.",
                      "address": {"postalAddress": {"addressLocality": "Montreal", "addressRegion": "QC"}}}]}
    assert "Job Title: Data Analyst" in posting_from_json(ash, feed)
    assert posting_from_json(ash, {"jobs": []}) is None

    sr = api_request("https://jobs.smartrecruiters.com/Maple/123-dev")
    text = posting_from_json(sr, {"name": "Developer", "company": {"name": "Maple"},
                                  "location": {"city": "Halifax", "region": "NS"},
                                  "jobAd": {"sections": {"jobDescription": {"title": "The role", "text": DESC}}}})
    assert "Location: Halifax, NS" in text and "Python" in text


# ---- posting_reader with a fake network ---------------------------------------
@pytest.fixture
def no_dns(monkeypatch):
    monkeypatch.setattr(posting_reader, "_check_public_url", lambda url: None)


def _client(routes: dict):
    def handler(request: httpx.Request):
        body = routes.get(str(request.url))
        if body is None:
            return httpx.Response(404)
        if isinstance(body, str):
            return httpx.Response(200, text=body, headers={"content-type": "text/html"})
        return httpx.Response(200, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_workday_link_is_read_from_its_feed(no_dns):
    link = "https://maple.wd3.myworkdayjobs.com/en-US/MapleCareers/job/Ottawa-ON/Junior-Developer_JR-1042"
    feed = "https://maple.wd3.myworkdayjobs.com/wday/cxs/maple/MapleCareers/job/Ottawa-ON/Junior-Developer_JR-1042"
    client = _client({feed: {"jobPostingInfo": {"title": "Junior Developer", "location": "Ottawa, ON",
                                                "jobDescription": DESC}},
                      link: "<html><body><div id=root></div></body></html>"})
    out = posting_reader.fetch_posting(link, client=client)
    assert out["source"] == "workday" and out["url"] == link and "Junior Developer" in out["text"]


def test_feed_failure_falls_back_to_the_page(no_dns):
    link = "https://boards.greenhouse.io/maple/jobs/77"
    page = "<html><head><title>Dev</title></head><body><main>" + ("Python developer role. " * 5) + "</main></body></html>"
    out = posting_reader.fetch_posting(link, client=_client({link: page}))  # the feed answers 404
    assert out["source"] == "html" and "Python developer" in out["text"]


def test_javascript_page_uses_the_meta_description(no_dns):
    link = "https://careers.example.ca/job/9"
    page = ('<html><head><title>Dev</title><meta property="og:description" content="We need a Python developer '
            'who knows React, SQL and Docker to build our web apps in Ottawa."></head><body><div id=app></div></body></html>')
    out = posting_reader.fetch_posting(link, client=_client({link: page}))
    assert out["source"] == "meta" and "React" in out["text"]


def test_empty_page_still_gives_a_clear_error(no_dns):
    link = "https://careers.example.ca/job/10"
    with pytest.raises(posting_reader.PostingFetchError, match="Paste the text"):
        posting_reader.fetch_posting(link, client=_client({link: "<html><body><div id=app></div></body></html>"}))


# ---- bug report 2026-12-01 (Workday HTTP 429) -------------------------------------------------
def _blocking_client(block_browser_ua: bool, routes: dict):
    def handler(request: httpx.Request):
        if block_browser_ua and "Mozilla" in request.headers.get("user-agent", ""):
            return httpx.Response(429)
        body = routes.get(str(request.url))
        if body is None:
            return httpx.Response(429 if not block_browser_ua else 404)
        if isinstance(body, str):
            return httpx.Response(200, text=body, headers={"content-type": "text/html"})
        return httpx.Response(200, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True,
                        headers=posting_reader._HEADERS)


def test_workday_feed_is_read_when_the_browser_user_agent_gets_429(no_dns):
    link = "https://mitel.wd3.myworkdayjobs.com/mitelcareers/job/Ottawa/Junior-Full-Stack-Web-Developer_R013211?source=LinkedIn"
    feed = "https://mitel.wd3.myworkdayjobs.com/wday/cxs/mitel/mitelcareers/job/Ottawa/Junior-Full-Stack-Web-Developer_R013211"
    client = _blocking_client(True, {feed: {"jobPostingInfo": {"title": "Junior Full Stack Web Developer",
                                                               "location": "Ottawa, ON", "jobDescription": DESC}}})
    out = posting_reader.fetch_posting(link, client=client)
    assert out["source"] == "workday" and "Junior Full Stack Web Developer" in out["text"]


def test_blocked_site_says_to_paste_the_text(no_dns):
    link = "https://careers.example.ca/job/429"
    with pytest.raises(posting_reader.PostingFetchError, match="blocked.*Paste the text"):
        posting_reader.fetch_posting(link, client=_blocking_client(False, {}))


# ---- flow step 2: a page built with JavaScript is read in a real browser (Playwright) -----------
_JS_PAGE = """<html><head><title>Careers</title></head><body><div id=app></div><script>
document.getElementById('app').innerHTML = '<main><h1>Junior Data Analyst</h1><p>Company: Birch Lane Health</p>'
 + '<p>Location: Ottawa, ON</p><p>We need SQL, Python, Excel and Power BI to build reports for our clinics. '
 + 'You will work with the data team on dashboards and data quality.</p></main>';
</script></body></html>"""
_LOGIN_PAGE = "<html><body><form><p>Sign in to see this job</p><input type=password></form></body></html>"


def _serve(pages: dict):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = pages.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("content-type", "text/html")
            self.end_headers()
            self.wfile.write((body or "").encode())

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _browser_or_skip():
    pytest.importorskip("playwright")
    from backend.text_recognition.dependent.page_renderer import RenderUnavailable, render_page

    try:
        render_page("data:text/html,<p>hi</p>", lambda url: None, timeout=20)
    except RenderUnavailable as exc:
        if "No browser" in str(exc):
            pytest.skip(f"no browser on this computer: {exc}")


def test_javascript_page_is_read_in_a_real_browser(no_dns):
    _browser_or_skip()
    server = _serve({"/job/1": _JS_PAGE})
    try:
        link = f"http://127.0.0.1:{server.server_port}/job/1"
        with pytest.raises(posting_reader.PostingFetchError):
            posting_reader.fetch_posting(link, browser=False)  # the plain request sees an empty page
        out = posting_reader.fetch_posting(link, browser=True)
        assert out["source"] == "browser" and "Junior Data Analyst" in out["text"] and "Power BI" in out["text"]
    finally:
        server.shutdown()


def test_browser_never_opens_a_private_address_and_skips_login_walls(monkeypatch):
    _browser_or_skip()
    server = _serve({"/job/2": _JS_PAGE, "/login": _LOGIN_PAGE})
    try:
        link = f"http://127.0.0.1:{server.server_port}/job/2"
        # The real rule: 127.0.0.1 is refused, so the browser must not read it either
        assert posting_reader._read_in_browser(link) is None
        monkeypatch.setattr(posting_reader, "_check_public_url", lambda url: None)
        assert posting_reader._read_in_browser(f"http://127.0.0.1:{server.server_port}/login") is None
    finally:
        server.shutdown()
