"""Cover letter generator (C2) with the offline stub writer - no AI model needed."""
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.text_generation.independent.cover_letter_prompts import (
    build_cover_letter_prompt,
    clean_letter,
    unsupported_numbers,
    unsupported_skills,
)

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")
OTHER_POSTING = ("AZ Truck Driver at Northern Freight, Sudbury ON. Long haul routes across Ontario, "
                 "clean driving abstract, able to lift 50 lbs.")


def _resume_and_posting():
    resume = client.post("/api/resumes/text", json={"name": "CL resume", "text": RESUME}).json()
    posting = client.post("/api/postings/text", json={"text": POSTING}).json()
    return resume, posting


# ---- pure helpers -----------------------------------------------------------------
def test_unsupported_skills_flags_claims_not_learning():
    missing = ["TypeScript", "AWS"]
    assert unsupported_skills("I build features with React and TypeScript every day.", missing) == ["TypeScript"]
    assert unsupported_skills("I am eager to learn TypeScript and AWS.", missing) == []
    assert unsupported_skills("I use Python and Flask.", missing) == []


def test_unsupported_numbers_flags_invented_results():
    resume = "Trained 5 new team members. Supported 30+ staff computers. Diploma (2024 - 2026)."
    today = date(2026, 11, 28)
    letter = "November 28, 2026. I trained 5 people, supported 30+ computers and cut errors by 20%, 95 percent of the time."
    assert unsupported_numbers(letter, resume, today=today) == ["20%", "95%"]
    assert unsupported_numbers("I supported 30% of the office.", resume, today=today) == ["30%"]  # 30+ is not 30%
    assert unsupported_numbers("My diploma (2024 - 2026).", resume, today=today) == []


def test_clean_letter_removes_chatter_and_markdown():
    raw = "Here is your cover letter:\n```\n# Alex Martin\n\n**Dear Hiring Manager,**\n\n\n\nBody.\n```"
    assert clean_letter(raw) == "Alex Martin\n\nDear Hiring Manager,\n\nBody."


def test_prompt_contains_rules_inputs_and_tone():
    p = build_cover_letter_prompt("resume text", "posting text", ["Python"], ["AWS"], ["Docker"], "concise", "mention Ottawa")
    assert "Python" in p and "AWS" in p and "under 220 words" in p and "mention Ottawa" in p


# ---- API ---------------------------------------------------------------------------
def test_write_edit_save_and_list():
    resume, posting = _resume_and_posting()
    r = client.post("/api/cover-letters", json={"resume_id": resume["id"], "posting_id": posting["id"], "tone": "concise"})
    assert r.status_code == 200, r.text
    letter = r.json()
    text = letter["text"]
    assert letter["llm"]["provider"] == "stub" and letter["tone"] == "concise" and letter["based_on"] == "resume"
    assert text.startswith("Alex Martin") and "Dear Hiring Manager," in text and text.rstrip().endswith("Alex Martin")
    assert "Junior Full Stack Developer" in text and "Maple Software" in text
    assert letter["check_skills"] == [] and letter["check_numbers"] == []  # the template never invents

    edited = client.put(f"/api/cover-letters/{letter['id']}", json={"text": text + "\n\nP.S. Edited."}).json()
    assert edited["edited"] is True and edited["text"].endswith("P.S. Edited.")

    saved = client.post(f"/api/cover-letters/{letter['id']}/save", json={"format": "txt"}).json()
    assert saved["saved"].endswith("_cover_letter.txt")
    assert client.get(f"/api{saved['download_url'].removeprefix('/api')}").status_code == 200

    listed = client.get("/api/cover-letters", params={"posting_id": posting["id"]}).json()
    assert [x["id"] for x in listed] == [letter["id"]] and "text" not in listed[0]


def test_based_on_tailored_resume_and_wrong_posting():
    resume, posting = _resume_and_posting()
    tailored = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    # Facts always come from the ORIGINAL resume (an AI-tailored one may contain invented numbers)
    r = client.post("/api/cover-letters", json={"posting_id": posting["id"], "tailored_id": tailored["id"]})
    assert r.status_code == 200 and r.json()["based_on"] == "resume"
    assert r.json()["tailored_id"] == tailored["id"]

    other = client.post("/api/postings/text", json={"text": OTHER_POSTING}).json()
    r = client.post("/api/cover-letters", json={"posting_id": other["id"], "tailored_id": tailored["id"]})
    assert r.status_code == 400
    assert client.post("/api/cover-letters", json={"posting_id": "nope", "resume_id": resume["id"]}).status_code == 404


def test_saved_with_application_and_reset_when_posting_changes():
    resume, posting = _resume_and_posting()
    letter = client.post("/api/cover-letters", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    a = client.post("/api/applications", json={"resume_id": resume["id"], "resume_source": "upload",
                                                "posting_id": posting["id"]}).json()

    r = client.patch(f"/api/applications/{a['id']}", json={"cover_letter_id": letter["id"]})
    assert r.status_code == 200 and r.json()["cover_letter_id"] == letter["id"]
    detail = client.get(f"/api/applications/{a['id']}").json()
    assert detail["cover_letter"]["id"] == letter["id"] and detail["cover_letter"]["text"]

    # A letter for another posting is refused
    other = client.post("/api/postings/text", json={"text": OTHER_POSTING}).json()
    wrong = client.post("/api/cover-letters", json={"resume_id": resume["id"], "posting_id": other["id"]}).json()
    assert client.patch(f"/api/applications/{a['id']}", json={"cover_letter_id": wrong["id"]}).status_code == 400

    # Changing the posting clears the letter (it was written for the old job)
    r = client.patch(f"/api/applications/{a['id']}", json={"posting_id": other["id"]}).json()
    assert r["cover_letter_id"] is None


def test_edit_rechecks_flagged_lines():
    from backend.storage.dependent.store import COVER_LETTERS, get_store

    resume, posting = _resume_and_posting()
    letter = client.post("/api/cover-letters", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    # Pretend the AI wrote two bad lines
    get_store().update(COVER_LETTERS, letter["id"], {
        "text": "I use TypeScript daily and improved sales by 40%.", "check_skills": ["TypeScript"], "check_numbers": ["40%"],
    })
    fixed = client.put(f"/api/cover-letters/{letter['id']}", json={"text": "I am eager to learn more. I improved sales."}).json()
    assert fixed["check_skills"] == [] and fixed["check_numbers"] == []
    half = client.put(f"/api/cover-letters/{letter['id']}", json={"text": "I improved sales by 40% last year."}).json()
    assert half["check_numbers"] == []  # only lines that were flagged before stay flagged; this one was removed above


def test_interest_in_the_job_is_not_a_claim():
    missing = ["TypeScript", "Node.js"]
    text = "I was drawn to this role because of the opportunity to work with React and TypeScript."
    assert unsupported_skills(text, missing) == []
    assert unsupported_skills("I build REST APIs with Node.js every day.", missing) == ["Node.js"]


# ---- 8 Dec 2026: what a model writes after the letter; skills the resume does not list ---------
def test_closing_remarks_after_the_letter_are_removed():
    from backend.text_generation.independent.cover_letter_prompts import clean_letter

    raw = "Here’s your cover letter:\n\nDear Hiring Manager,\n\nBody.\n\nSincerely,\nAlex\n\nLet me know if you want changes!"
    assert clean_letter(raw) == "Dear Hiring Manager,\n\nBody.\n\nSincerely,\nAlex"
    kept = "Dear Hiring Manager,\n\nI hope this letter finds you well.\n\nSincerely,\nAlex"
    assert clean_letter(kept) == kept


def test_a_skill_the_resume_does_not_list_is_flagged_even_if_the_job_does_not_ask_for_it(monkeypatch):
    from backend.text_generation.dependent import cover_letter_writer as writer

    class FakeLLM:
        name, model = "fake", "m"

        def describe(self):
            return {"provider": "fake", "model": "m"}

        def generate(self, system, prompt):
            return ("Dear Hiring Manager,\n\n" + "I build web apps with Python and SQL for my college projects. " * 6
                    + "I also know Kubernetes well.\n\nSincerely,\nAlex")

    monkeypatch.setattr(writer, "get_llm", lambda provider=None: FakeLLM())
    out = writer.write_cover_letter("Alex\nSkills: Python, SQL", "Job Title: Developer\nCompany: Acme\nPython and SQL")
    assert out["llm"]["provider"] == "fake" and "Kubernetes" in out["check_skills"]
