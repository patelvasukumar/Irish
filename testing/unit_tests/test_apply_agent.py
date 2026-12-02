"""
C9 Apply agent: field rules, site rules, the session flow with a fake
browser, and the real agent in a real (invisible) browser on a fake
Workday-style job site (testing/unit_tests/fake_portal/).
"""
import functools
import http.server
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.apply_agent.dependent import agent_service
from backend.apply_agent.independent.answer_prompts import parse_answer
from backend.apply_agent.independent.field_rules import (
    category,
    clean_label,
    group_sections,
    pick_option,
    plan_field,
    profile_key,
    profile_values,
    question_key,
)
from backend.apply_agent.independent.session_rules import CommandError, check_command, tracker_note
from backend.apply_agent.independent.site_rules import (
    detect_site,
    is_captcha_frame,
    looks_submitted,
    nav_buttons,
    start_button,
)
from backend.main import app
from backend.storage.dependent.store import get_store

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")
PORTAL = Path(__file__).resolve().parent / "fake_portal"

PROFILE = {
    "full_name": "Vasu Patel", "email": "vasu@example.com", "phone": "613-555-0100",
    "city": "Ottawa", "province": "ON", "summary": "", "skills": [], "experience": [],
    "education": [{"credential": "Computer Engineering Technology", "institution": "Algonquin College",
                   "start": "2024", "end": ""}],
    "projects": [], "certifications": [],
}


# ---- field rules ------------------------------------------------------------------
def test_labels_map_to_profile_fields():
    assert profile_key("First Name*") == "first_name"
    assert profile_key("Legal Last Name") == "last_name"
    assert profile_key("Phone Number") == "phone"
    assert profile_key("Phone Device Type") == "phone_type"
    assert profile_key("Country Phone Code") == "phone_code"
    assert profile_key("Country/Territory") == "country"
    assert profile_key("State/Province") == "province"
    assert profile_key("Postal Code") == "postal_code"
    assert profile_key("Address Line 1") == "address"
    assert profile_key("Email Address") == "email"
    assert profile_key("Middle Name") is None
    assert profile_key("anything", autocomplete="given-name") == "first_name"
    assert clean_label("Country select one required") == "Country"
    assert question_key("How did you hear about us?*") == "how did you hear about us"


def test_profile_values_split_the_name_and_expand_the_province():
    vals = profile_values(PROFILE)
    assert vals["first_name"] == "Vasu" and vals["last_name"] == "Patel"
    assert vals["province"] == "Ontario" and vals["school"] == "Algonquin College"
    assert "postal_code" not in vals  # unknown -> asked


def test_pick_option():
    assert pick_option("ON", ["Alberta", "Ontario"]) == "Ontario"
    assert pick_option("Ontario", ["AB", "ON", "QC"]) == "ON"
    assert pick_option("y", ["Yes", "No"]) == "Yes"
    assert pick_option("No", ["None of the above", "No, I am not", "Yes"]) == "No, I am not"
    assert pick_option("Canada", ["United States (+1)", "Canada (+1)"]) == "Canada (+1)"
    assert pick_option("Mars", ["Canada"]) is None
    assert pick_option("anything", None) == "anything"


def test_personal_legal_and_consent_questions_are_never_guessed():
    assert category("Gender") == "sensitive"
    assert category("Are you legally authorized to work in Canada?") == "legal"
    assert category("Will you now or in the future require sponsorship?") == "legal"
    assert category("I agree to the privacy policy", "checkbox") == "consent"
    assert category("First Name") == "profile"
    assert category("How did you hear about us?") == "question"

    vals = profile_values(PROFILE)
    gender = plan_field({"id": "1", "kind": "select", "label": "Gender*", "required": True,
                         "options": ["Male", "Female", "I don't wish to answer"]}, vals, {})
    assert gender["ask"] and gender["sensitive"] and not gender["save_default"]
    auth = plan_field({"id": "2", "kind": "radio", "label": "Are you legally authorized to work in Canada?",
                       "required": True, "options": ["Yes", "No"]}, vals, {})
    assert auth["ask"] and auth["category"] == "legal"
    # ... unless the user saved the answer themselves
    saved = {question_key("Are you legally authorized to work in Canada?"): "yes"}
    auth = plan_field({"id": "2", "kind": "radio", "label": "Are you legally authorized to work in Canada?",
                       "required": True, "options": ["Yes", "No"]}, vals, saved)
    assert not auth["ask"] and auth["value"] == "Yes" and auth["source"] == "saved"
    consent = plan_field({"id": "3", "kind": "checkbox", "label": "I agree to the terms", "required": True}, vals, saved)
    assert consent["ask"] and not consent["can_save"]
    sin = plan_field({"id": "4", "kind": "text", "label": "Social Insurance Number", "required": True}, vals, {})
    assert sin["ask"] and not sin["can_save"]


def test_plan_sources():
    vals = profile_values(PROFILE)
    plan = functools.partial(plan_field, profile_vals=vals, saved={"how did you hear about us": "LinkedIn"})
    assert plan({"id": "a", "kind": "text", "label": "First Name", "required": True})["value"] == "Vasu"
    p = plan({"id": "b", "kind": "select", "label": "Province", "required": True, "options": ["Alberta", "Ontario"]})
    assert p["value"] == "Ontario" and p["source"] == "profile"
    p = plan({"id": "c", "kind": "listbox", "label": "Country", "required": True, "options": ["Canada", "Mexico"]})
    assert p["value"] == "Canada" and p["source"] == "default"
    p = plan({"id": "d", "kind": "select", "label": "How did you hear about us?", "required": True,
              "options": ["Friend", "LinkedIn"]})
    assert p["value"] == "LinkedIn" and p["source"] == "saved"
    assert plan({"id": "e", "kind": "text", "label": "Postal Code", "required": True})["ask"]
    assert plan({"id": "f", "kind": "text", "label": "Favourite team sport", "required": False})["source"] == "empty"
    assert plan({"id": "g", "kind": "file", "label": "Resume/CV", "required": True})["source"] == "resume_file"
    assert plan({"id": "h", "kind": "file", "label": "Transcript", "required": True})["source"] == "manual"
    assert plan({"id": "i", "kind": "textarea", "label": "Why us?", "required": True})["ai"] is True
    assert plan({"id": "j", "kind": "text", "label": "City", "required": True, "value": "Kanata"})["source"] == "site"
    assert plan({"id": "k", "kind": "checkbox", "label": "I have a preferred name", "required": False})["source"] == "empty"
    p = plan({"id": "l", "kind": "combo", "label": "Location (City)", "required": True})
    assert p["value"] == "Ottawa, Ontario"


def test_group_sections_merges_tiny_groups():
    fields = [{"section": "Personal"}, {"section": "Personal"}, {"section": "Phone"},
              {"section": "Questions"}, {"section": "Questions"}]
    groups = group_sections(fields)
    assert [(t, len(f)) for t, f in groups] == [("Personal", 3), ("Questions", 2)]


# ---- site rules -------------------------------------------------------------------
def test_site_rules():
    assert detect_site("https://maple.wd3.myworkdayjobs.com/en-US/careers/job/123") == "workday"
    assert detect_site("https://boards.greenhouse.io/maple/jobs/1") == "greenhouse"
    assert detect_site("https://jobs.lever.co/maple/abc") == "lever"
    buttons = [{"id": "1", "text": "Apply"}, {"id": "2", "text": "Apply Manually"},
               {"id": "3", "text": "Autofill with Resume"}]
    assert start_button(buttons)["id"] == "3"
    nav = nav_buttons([{"id": "1", "text": "Back"}, {"id": "2", "text": "Save and Continue",
                                                     "automation_id": "bottom-navigation-next-button"}])
    assert nav["next"]["id"] == "2" and nav["submit"] is None
    nav = nav_buttons([{"id": "9", "text": "Submit", "automation_id": "bottom-navigation-next-button"}])
    assert nav["submit"]["id"] == "9"
    assert nav_buttons([{"id": "1", "text": "Submit Application"}])["submit"]["id"] == "1"
    assert looks_submitted("Thank you for applying! Your application has been submitted.")
    assert looks_submitted("Application Submitted")
    assert not looks_submitted("Submit your application below")
    assert is_captcha_frame("https://www.google.com/recaptcha/api2/bframe?k=x")
    assert not is_captcha_frame("https://www.google.com/recaptcha/api2/anchor?k=x&size=invisible")


def test_session_rules_and_ai_answers():
    check_command("waiting_for_review", "review")
    with pytest.raises(CommandError):
        check_command("filling", "submit")
    with pytest.raises(CommandError):
        check_command("submitted", "stop")
    note = tracker_note([{"label": "Gender", "value": "Male", "sensitive": True, "source": "you"},
                         {"label": "City", "value": "Ottawa", "source": "profile"}], "workday")
    assert "Gender: (answered)" in note and "City: Ottawa" in note and "Male" not in note
    assert parse_answer("UNKNOWN") is None
    assert parse_answer("The resume does not mention this; not mentioned in the resume.") is None
    assert parse_answer("I enjoy building web apps with Python and React for real users.").startswith("I enjoy")


# ---- helpers for the flow tests ---------------------------------------------------------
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


def _application(url: str, title: str) -> dict:
    resume = client.post("/api/resumes/upload", files={"file": ("resume.txt", RESUME.encode(), "text/plain")}).json()
    text = POSTING.replace("Job Title: Junior Full Stack Developer", f"Job Title: {title}", 1)
    posting = client.post("/api/postings/text", json={"text": text, "url": url}).json()
    t = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    r = client.post("/api/applications", json={
        "resume_id": resume["id"], "resume_source": "upload", "posting_id": posting["id"],
        "match_score": 60, "tailored_id": t["id"],
    })
    assert r.status_code == 200, r.text
    return r.json()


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


def _question(snap: dict, text: str) -> dict:
    return next(q for q in snap["questions"] if text.lower() in q["label"].lower())


# ---- the flow with a fake browser (no Playwright needed) --------------------------------
class FakeDriver:
    """Two pages: a form, then a page with only a Submit button, then 'thank you'."""

    browser_name = "Fake browser"

    def __init__(self):
        self.page = 0
        self.open = False
        self.values: dict[str, str] = {}

    async def start(self):
        self.open = True

    async def goto(self, url):
        self.page = 0

    def url(self):
        return f"fake://page{self.page}"

    async def settle(self, extra_ms=0):
        pass

    async def is_open(self):
        return self.open

    async def close(self):
        self.open = False

    async def page_text(self):
        return "Thanks for applying, your application has been submitted." if self.page == 2 else "Apply"

    async def captcha(self):
        return False

    async def login_form(self):
        return {"passwords": 0}

    async def scan(self, site="generic"):
        if self.page != 0:
            return []
        fields = [
            {"id": "f1", "kind": "text", "label": "First Name*", "required": True, "section": "My Information"},
            {"id": "f2", "kind": "email", "label": "Email*", "required": True, "section": "My Information"},
            {"id": "f3", "kind": "text", "label": "Postal Code*", "required": True, "section": "My Information"},
            {"id": "f4", "kind": "file", "label": "Resume", "required": True, "section": "My Information"},
        ]
        for f in fields:
            f["value"] = self.values.get(f["id"], "")
        return fields

    async def buttons(self):
        if self.page == 0:
            return [{"id": "next", "text": "Next"}]
        if self.page == 1:
            return [{"id": "submit", "text": "Submit"}]
        return []

    async def click(self, button):
        self.page += 1

    async def page_errors(self):
        return []

    async def read_values(self, ids):
        return {i: self.values.get(i, "") for i in ids}

    async def fill(self, field, value):
        self.values[field["id"]] = Path(value).name if field["kind"] == "file" else value
        return None


@pytest.fixture
def fake_browser(monkeypatch):
    drivers = []

    def make():
        drivers.append(FakeDriver())
        return drivers[-1]

    monkeypatch.setattr(agent_service, "make_driver", make)
    yield drivers
    agent_service.shutdown()


def test_agent_flow_with_fake_browser(profile, fake_browser):
    app_row = _application("https://jobs.example.com/maple/1", "Junior Developer (agent fake)")
    r = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]

    snap = _wait(sid, ("waiting_for_answers",))
    assert [q["label"] for q in snap["questions"]] == ["Postal Code"]
    # a command that does not fit the state is refused
    assert client.post(f"/api/apply-agent/{sid}/submit", json={"approve": True}).status_code == 409
    client.post(f"/api/apply-agent/{sid}/answers",
                json={"answers": [{"field_id": "f3", "value": "K2G 1V8", "save": True}]})

    snap = _wait(sid, ("waiting_for_review",))
    rows = {row["label"]: row for row in snap["review"]["rows"]}
    assert rows["First Name"]["value"] == "Vasu" and rows["First Name"]["source"] == "profile"
    assert rows["Postal Code"]["source"] == "you"
    assert rows["Resume"]["value"].endswith(".pdf") and rows["Resume"]["source"] == "resume_file"
    client.post(f"/api/apply-agent/{sid}/review",
                json={"action": "continue", "edits": [{"field_id": "f1", "value": "Vasukumar"}]})

    snap = _wait(sid, ("waiting_for_submit",))
    rows = {row["label"]: row for row in snap["summary"][0]["rows"]}
    assert rows["First Name"]["value"] == "Vasukumar" and rows["First Name"]["source"] == "you"
    assert fake_browser[0].values["f1"] == "Vasukumar"
    client.post(f"/api/apply-agent/{sid}/submit", json={"approve": True})

    snap = _wait(sid, ("submitted",))
    assert snap["job"]["company"] == "Maple Software"
    job = client.get(f"/api/tracker/jobs/{snap['job']['id']}").json()
    assert "Irish apply agent" in job["notes"] and "Postal Code: K2G 1V8" in job["notes"]
    assert all(a["id"] != app_row["id"] for a in client.get("/api/applications").json())
    saved = {a["key"]: a for a in client.get("/api/apply-answers").json()}
    assert saved["postal code"]["answer"] == "K2G 1V8"
    # latest session of the application
    assert client.get(f"/api/applications/{app_row['id']}/apply-agent").json()["id"] == sid
    # clean up the saved answer
    assert client.delete(f"/api/apply-answers/{saved['postal code']['id']}").status_code == 200


def test_agent_does_not_submit_without_permission(profile, fake_browser):
    app_row = _application("https://jobs.example.com/maple/2", "Junior Developer (agent no submit)")
    sid = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={}).json()["id"]
    snap = _wait(sid, ("waiting_for_answers",))
    client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [{"field_id": "f3", "value": "K2G 1V8"}]})
    _wait(sid, ("waiting_for_review",))
    client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})
    _wait(sid, ("waiting_for_submit",))
    client.post(f"/api/apply-agent/{sid}/submit", json={"approve": False})
    snap = _wait(sid, ("stopped",))
    assert "Not submitted" in snap["message"]
    assert fake_browser[0].page == 1  # never clicked Submit
    # still in Application progress, waiting for "Mark as submitted"
    apps = {a["id"]: a for a in client.get("/api/applications").json()}
    assert apps[app_row["id"]]["waiting_to_submit"] is True
    # the answer was not saved (save was not ticked)
    assert all(a["key"] != "postal code" for a in client.get("/api/apply-answers").json())
    assert client.post(f"/api/apply-agent/{sid}/close").status_code == 200


def test_agent_needs_a_posting_link(profile, fake_browser):
    app_row = _application(None, "Junior Developer (agent no link)")
    r = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={})
    assert r.status_code == 400 and "no link" in r.json()["detail"]


# ---- the real agent in a real browser -------------------------------------------------------
@pytest.fixture
def portal():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PORTAL))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_agent_in_a_real_browser(profile, portal):
    pytest.importorskip("playwright")
    cred = client.post("/api/credentials", json={
        "company": "Maple Software", "site_url": portal + "/", "username": "vasu@example.com",
        "password": "secret-pass", "permission_to_apply": True,
    }).json()
    app_row = _application(portal + "/index.html", "Junior Developer (real browser)")
    r = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={"credential_id": cred["id"]})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    try:
        try:
            snap = _wait(sid, ("waiting_for_answers",), timeout=90)
        except AssertionError as exc:
            if "Could not open" in str(exc) or "needs Playwright" in str(exc):
                pytest.skip(f"no browser on this computer: {exc}")
            raise

        # Page 1 "My Information": signed in by itself; asks only what the profile lacks
        assert snap["section"] == "My Information"
        assert sorted(q["label"] for q in snap["questions"]) == ["How did you hear about us?", "Postal Code"]
        hear = _question(snap, "hear")
        assert "LinkedIn" in hear["options"] and hear["can_save"]
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [
            {"field_id": _question(snap, "postal")["field_id"], "value": "K2G 1V8"},
            {"field_id": hear["field_id"], "value": "linkedin", "save": True},
        ]})
        snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["First Name"]["value"] == "Vasu" and rows["Last Name"]["value"] == "Patel"
        assert rows["Country"]["value"] == "Canada" and rows["Country"]["source"] == "profile"
        assert rows["Province"]["value"] == "Ontario"
        assert rows["Phone Device Type"]["value"] == "Mobile"
        assert rows["How did you hear about us?"]["value"] == "LinkedIn"
        assert not [r for r in rows.values() if r["warning"]], rows
        # change the phone number in the review: the agent types the new one in
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue", "edits": [
            {"field_id": rows["Phone Number"]["field_id"], "value": "613-555-0199"}]})

        # Page 2: legal question, written question (offline AI cannot answer), resume upload, consent
        snap = _wait(sid, ("waiting_for_answers",))
        assert snap["section"] == "Application Questions"
        labels = sorted(q["label"] for q in snap["questions"])
        assert labels == ["Are you legally authorized to work in Canada?", "I agree to the privacy policy",
                          "Why do you want to work at Maple Software?"]
        agree = _question(snap, "agree")
        assert agree["can_save"] is False
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [
            {"field_id": _question(snap, "legally")["field_id"], "value": "Yes", "save": True},
            {"field_id": _question(snap, "why")["field_id"], "value": "I like building useful web apps."},
            {"field_id": agree["field_id"], "value": "Yes"},
        ]})
        snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["Resume/CV"]["value"] == "Vasu_Patel_Resume.pdf"
        assert rows["Preferred Name"]["value"] == "Vasu"
        assert not [r for r in rows.values() if r["warning"]], rows
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        # Review page: asks before it submits
        snap = _wait(sid, ("waiting_for_submit",))
        assert [s["section"] for s in snap["summary"]] == ["My Information", "Application Questions"]
        client.post(f"/api/apply-agent/{sid}/submit", json={"approve": True})
        snap = _wait(sid, ("submitted",), timeout=60)

        job = client.get(f"/api/tracker/jobs/{snap['job']['id']}").json()
        assert job["title"] == "Junior Developer (real browser)"
        assert "Phone Number: 613-555-0199" in job["notes"]
        keys = {a["key"]: a for a in client.get("/api/apply-answers").json()}
        assert keys["how did you hear about us"]["answer"] == "LinkedIn"
        assert keys["are you legally authorized to work in canada"]["answer"] == "Yes"
        assert "postal code" not in keys and "i agree to the privacy policy" not in keys
        for a in keys.values():
            client.delete(f"/api/apply-answers/{a['id']}")
    finally:
        agent_service.shutdown()
        client.delete(f"/api/credentials/{cred['id']}")


def test_agent_asks_again_when_the_site_says_something_is_missing(profile, portal):
    pytest.importorskip("playwright")
    app_row = _application(portal + "/step1.html", "Junior Developer (site error)")
    sid = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={}).json()["id"]
    try:
        try:
            snap = _wait(sid, ("waiting_for_answers",), timeout=90)
        except AssertionError as exc:
            if "Could not open" in str(exc) or "needs Playwright" in str(exc):
                pytest.skip(f"no browser on this computer: {exc}")
            raise
        # leave Postal Code empty: the site refuses to go on
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [
            {"field_id": _question(snap, "hear")["field_id"], "value": "Friend"}]})
        snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["Postal Code"]["display"] == "Left empty"
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        # same page again, with the site's error message, asking only for the missing answer
        snap = _wait(sid, ("waiting_for_answers",))
        assert [q["label"] for q in snap["questions"]] == ["Postal Code"]
        assert any("postal" in e for e in snap["errors"])
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [
            {"field_id": snap["questions"][0]["field_id"], "value": "K2G 1V8"}]})
        snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["Postal Code"]["value"] == "K2G 1V8" and rows["First Name"]["source"] == "site"
        # stop here: nothing is submitted and the application stays in progress
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "stop"})
        snap = _wait(sid, ("stopped",))
        assert "Stopped after" in snap["message"]
        apps = {a["id"]: a for a in client.get("/api/applications").json()}
        assert apps[app_row["id"]]["waiting_to_submit"] is True
    finally:
        agent_service.shutdown()


def test_agent_on_a_one_page_form_with_sections(profile, portal):
    pytest.importorskip("playwright")
    app_row = _application(portal + "/onepage.html", "Junior Developer (one page)")
    sid = client.post(f"/api/applications/{app_row['id']}/apply-agent", json={}).json()["id"]
    try:
        try:
            snap = _wait(sid, ("waiting_for_review", "waiting_for_answers"), timeout=90)
        except AssertionError as exc:
            if "Could not open" in str(exc) or "needs Playwright" in str(exc):
                pytest.skip(f"no browser on this computer: {exc}")
            raise
        # first section: everything comes from the profile, the city from a type-to-search box
        assert snap["state"] == "waiting_for_review" and snap["review"]["section"] == "Apply for this Job"
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["Location (City)"]["value"] == "Ottawa, Ontario, Canada"
        assert rows["Resume/CV"]["source"] == "resume_file"
        assert not [r for r in rows.values() if r["warning"]], rows
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        # second section: the optional personal question is left empty, the required one is asked
        snap = _wait(sid, ("waiting_for_answers",))
        assert snap["section"] == "Voluntary Self-Identification"
        [q] = snap["questions"]
        assert q["label"] == "Veteran Status" and q["sensitive"] and q["save_default"] is False
        client.post(f"/api/apply-agent/{sid}/answers", json={"answers": [
            {"field_id": q["field_id"], "value": "I don't wish to answer"}]})
        snap = _wait(sid, ("waiting_for_review",))
        rows = {row["label"]: row for row in snap["review"]["rows"]}
        assert rows["Gender"]["source"] == "empty"
        client.post(f"/api/apply-agent/{sid}/review", json={"action": "continue"})

        snap = _wait(sid, ("waiting_for_submit",))
        client.post(f"/api/apply-agent/{sid}/submit", json={"approve": True})
        snap = _wait(sid, ("submitted",), timeout=60)
        job = client.get(f"/api/tracker/jobs/{snap['job']['id']}").json()
        assert "Veteran Status: (answered)" in job["notes"]
    finally:
        agent_service.shutdown()
