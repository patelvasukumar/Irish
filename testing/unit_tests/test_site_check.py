"""
C7 + C8 - the tracker agent reads an application's status on the company's job site
(flow step 9: "it also checks the application page on company websites such as Workday").

The pure rules are tested on page text. The browser test signs in to the demo test
website with a saved login, opens "My applications" and reads the status; it is
skipped when no browser is installed.
"""
import functools
import http.server
import threading

import pytest
from fastapi.testclient import TestClient

from backend.job_tracker.independent.email_classifier import JobStatus
from backend.job_tracker.independent.site_status import candidate_home_url, status_from_page, status_word
from backend.main import app
from backend.text_recognition.dependent.posting_reader import DEMO_SITE_DIR

client = TestClient(app)


# ---- reading the status from the page text ----------------------------------------------
def test_status_words():
    assert status_word("In Review")[0] == JobStatus.APPLIED
    assert status_word("Interview scheduled")[0] == JobStatus.INTERVIEW
    assert status_word("Not Selected")[0] == JobStatus.REJECTED
    assert status_word("No longer under consideration")[0] == JobStatus.REJECTED
    assert status_word("Offer extended")[0] == JobStatus.SUCCESSFUL
    assert status_word("Offered benefits") is None  # "offered" is not an offer
    assert status_word("Ottawa, Ontario") is None


def test_status_is_read_from_the_jobs_own_table_row():
    page = ("My Applications\nJob\tApplied\tStatus\n"
            "Junior Full Stack Developer\tThis week\tInterview scheduled\n"
            "Senior Backend Developer\tLast month\tNot selected")
    found = status_from_page(page, "Junior Full Stack Developer")
    assert found["status"] == JobStatus.INTERVIEW and found["phrase"] == "Interview scheduled"
    # The other row's "Not selected" never leaks into this job.
    assert status_from_page(page, "Senior Backend Developer")["status"] == JobStatus.REJECTED


def test_status_is_read_from_a_card_layout():
    page = ("Candidate Home\nMy Applications\nActive\n"
            "QA Analyst\nR-10423\nOttawa, ON\nSubmitted 11/30/2026\nNot Selected\n"
            "Data Engineer Co Op\nR-20001\nIn Review")
    assert status_from_page(page, "QA Analyst")["status"] == JobStatus.REJECTED  # most decisive in its card
    assert status_from_page(page, "Data Engineer Co-op")["status"] == JobStatus.APPLIED


def test_unknown_job_or_title_with_status_words():
    page = "My Applications\nApplication Support Analyst\tSubmitted"
    assert status_from_page(page, "Application Support Analyst")["status"] == JobStatus.APPLIED
    missing = status_from_page(page, "Cloud Engineer")
    assert missing["status"] is None and missing["found_title"] is False
    assert status_from_page(page, None)["status"] is None


def test_workday_candidate_home_url():
    assert candidate_home_url("https://maple.wd3.myworkdayjobs.com/en-US/External/job/Ottawa/Dev_R1") == \
        "https://maple.wd3.myworkdayjobs.com/en-US/External/userHome"
    assert candidate_home_url("https://maple.wd3.myworkdayjobs.com/Careers/job/Dev_R2") == \
        "https://maple.wd3.myworkdayjobs.com/Careers/userHome"
    assert candidate_home_url("https://boards.greenhouse.io/acme/jobs/1") is None
    assert candidate_home_url(None) is None


# ---- permission rules (no browser needed) --------------------------------------------------
def _job(**extra):
    body = {"title": "Junior Full Stack Developer", "company": "Maple Software (site check)", **extra}
    return client.post("/api/tracker/jobs", json=body).json()


def test_site_check_needs_a_link_and_a_login_with_permission():
    no_link = _job()
    assert client.post(f"/api/tracker/jobs/{no_link['id']}/check-site").status_code == 400
    job = _job(url="https://careers.nologin-example.ca/jobs/1")
    detail = client.get(f"/api/tracker/jobs/{job['id']}").json()
    assert detail["site_check_possible"]["possible"] is False
    assert client.post(f"/api/tracker/jobs/{job['id']}/check-site").status_code == 403
    # A login without permission is never used.
    cred = client.post("/api/credentials", json={
        "company": "No Login Example", "site_url": "https://careers.nologin-example.ca/",
        "username": "me@example.com", "password": "x", "permission_to_apply": False}).json()
    assert client.post(f"/api/tracker/jobs/{job['id']}/check-site").status_code == 403
    client.delete(f"/api/credentials/{cred['id']}")


# ---- the real check on the demo test website ---------------------------------------------
@pytest.fixture
def demo_server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DEMO_SITE_DIR))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_site_check_signs_in_and_reads_the_status(demo_server):
    pytest.importorskip("playwright")
    cred = client.post("/api/credentials", json={
        "company": "Maple Software", "site_url": f"{demo_server}/",
        "username": "demo@maplesoftware.test", "password": "IrishDemo-2026", "permission_to_apply": True}).json()
    job = _job(url=f"{demo_server}/index.html")
    try:
        r = client.post(f"/api/tracker/jobs/{job['id']}/check-site")
        if r.status_code == 503:
            pytest.skip(f"no browser on this computer: {r.json()['detail']}")
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["status_changed"] is True and out["status"] == "Interview in progress"
        assert out["site_check"]["status_on_site"] == "Interview scheduled"
        detail = client.get(f"/api/tracker/jobs/{job['id']}").json()
        assert detail["status_history"][-1]["by"] == "site"
        assert detail["site_check"]["error"] is None
        # Checking again changes nothing: the agent only moves a status forward.
        assert client.post(f"/api/tracker/jobs/{job['id']}/check-site").json()["status_changed"] is False
    finally:
        client.delete(f"/api/credentials/{cred['id']}")
