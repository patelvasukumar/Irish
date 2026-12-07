"""
The demo test website (backend/demo_site, served at /demo-site): demo step 7 -
save a login for a test website, give permission, and the app opens the site
and signs in (C8), then fills the application (C9). The browser test runs the
real agent and is skipped when no browser is installed.
"""
import functools
import http.server
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.apply_agent.dependent import agent_service
from backend.main import app
from backend.storage.dependent.store import get_store
from backend.text_recognition.dependent.posting_reader import DEMO_SITE_DIR, demo_site_file

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
DEMO_ACCOUNT = {"username": "demo@maplesoftware.test", "password": "IrishDemo-2026"}
PROFILE = {
    "full_name": "Alex Martin", "email": "alex.martin@example.com", "phone": "613-555-0142",
    "city": "Ottawa", "province": "Ontario", "postal_code": "K2G 1V8", "summary": "", "skills": [],
    "experience": [], "projects": [], "certifications": [],
    "education": [{"credential": "Computer Programming", "institution": "Algonquin College", "start": "2024", "end": ""}],
}


def test_backend_serves_the_demo_site():
    page = client.get("/demo-site/")
    assert page.status_code == 200 and "Junior Full Stack Developer" in page.text
    assert "not a real company" in page.text
    assert client.get("/demo-site/signin.html").status_code == 200
    assert client.get("/demo-site/demo.css").status_code == 200


def test_demo_link_is_read_from_the_file_and_other_local_links_are_still_refused():
    r = client.post("/api/postings/link", json={"url": "http://127.0.0.1:8000/demo-site/"})
    assert r.status_code == 200, r.text
    posting = r.json()
    assert posting["title"] == "Junior Full Stack Developer" and posting["company"] == "Maple Software"
    assert posting["city"] == "Ottawa" and "React" in posting["analysis"]["skills"]
    assert posting["url"] == "http://127.0.0.1:8000/demo-site/"
    # The SSRF guard still blocks every other local address and any file outside the demo folder.
    assert client.post("/api/postings/link", json={"url": "http://127.0.0.1:8000/api/health"}).status_code == 422
    assert demo_site_file("http://127.0.0.1:8000/demo-site/../main.py") is None
    assert demo_site_file("http://192.168.1.5:8000/demo-site/index.html") is None


# ---- the real agent signs in to the demo site ----------------------------------------------
@pytest.fixture
def demo_server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DEMO_SITE_DIR))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture
def profile():
    store = get_store()
    old = store.get_singleton("profile")
    store.delete("_singletons", "profile")
    assert client.put("/api/profile", json=PROFILE).status_code == 200
    yield
    store.delete("_singletons", "profile")
    if old:
        store.insert("_singletons", old)


def _wait(session_id: str, states: tuple[str, ...], timeout: float = 60) -> dict:
    end = time.monotonic() + timeout
    snap = None
    while time.monotonic() < end:
        snap = client.get(f"/api/apply-agent/{session_id}").json()
        if snap["state"] in states:
            return snap
        if snap["state"] == "failed":
            break
        time.sleep(0.15)
    raise AssertionError(f"expected {states}, got {snap and snap['state']}: {snap and snap['message']}")


def test_agent_signs_in_to_the_demo_site_and_applies(profile, demo_server):
    pytest.importorskip("playwright")
    url = demo_server + "/index.html"
    cred = client.post("/api/credentials", json={
        "company": "Maple Software", "site_url": demo_server + "/", **DEMO_ACCOUNT, "permission_to_apply": True,
    }).json()
    assert "password" not in cred  # never sent back
    resume = client.post("/api/resumes/text", json={"name": "Alex", "text": RESUME}).json()
    posting_text = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")
    posting = client.post("/api/postings/text", json={
        "text": posting_text.replace("Junior Full Stack Developer", "Junior Full Stack Developer (demo site)", 1),
        "url": url,
    }).json()
    tailored = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    app_row = client.post("/api/applications", json={
        "resume_id": resume["id"], "resume_source": "upload", "posting_id": posting["id"],
        "match_score": 70, "tailored_id": tailored["id"],
    }).json()
    r = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={"credential_id": cred["id"]})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    try:
        try:
            snap = _wait(sid, ("waiting_for_answers", "waiting_for_review"), timeout=90)
        except AssertionError as exc:
            if "Could not open" in str(exc) or "needs Playwright" in str(exc):
                pytest.skip(f"no browser on this computer: {exc}")
            raise
        # Signed in with the saved login by itself: the first form is "My Information".
        assert snap["section"] == "My Information"
        if snap["state"] == "waiting_for_answers":
            answers = [{"field_id": q["field_id"], "value": (q.get("options") or ["LinkedIn"])[0]}
                       for q in snap["questions"]]
            client.post(f"/api/apply-agent/{sid}/answers", json={"answers": answers})
            snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row["value"] for row in snap["review"]["rows"]}
        assert rows["First Name"] == "Alex" and rows["Province"] == "Ontario" and rows["Country"] == "Canada"
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        snap = _wait(sid, ("waiting_for_answers",))
        assert snap["section"] == "Application Questions"
        answers = []
        for q in snap["questions"]:
            label = q["label"].lower()
            value = "Yes" if ("legally" in label or "agree" in label) else "I enjoy building web apps for real users."
            answers.append({"field_id": q["field_id"], "value": value})
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": answers})
        snap = _wait(sid, ("waiting_for_review",))
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        snap = _wait(sid, ("waiting_for_submit",))  # asks before it submits
        client.post(f"/api/apply-agent/{sid}/submit", json={"approve": True})
        snap = _wait(sid, ("submitted",), timeout=60)
        job = client.get(f"/api/tracker/jobs/{snap['job']['id']}").json()
        assert job["company"] == "Maple Software" and job["status"] == "Applied"
    finally:
        agent_service.shutdown()
        client.delete(f"/api/credentials/{cred['id']}")
