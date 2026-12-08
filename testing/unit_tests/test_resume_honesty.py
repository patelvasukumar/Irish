"""Honesty check for the tailored resume (C2): flag what is not in the original resume."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.storage.dependent.store import TAILORED, get_store
from backend.text_generation.independent.prompts import recheck_after_edit, resume_honesty_check

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")

ORIGINAL = "# Sam Lee\nSkills: Python, React, SQL\n- Built a web app used by 40 students"


def test_new_skills_and_numbers_are_flagged():
    tailored = ORIGINAL + "\n- Deployed it on AWS with Kubernetes and cut load time by 35%"
    check = resume_honesty_check(tailored, ORIGINAL)
    assert sorted(check["check_skills"]) == ["AWS", "Kubernetes"]
    assert check["check_numbers"] == ["35%"]


def test_reworded_resume_with_the_same_facts_is_not_flagged():
    tailored = "# Sam Lee\n## Skills\nReact, Python, SQL\n## Projects\n- Web app for 40 students"
    assert resume_honesty_check(tailored, ORIGINAL) == {"check_skills": [], "check_numbers": []}


def test_a_number_in_the_job_title_is_allowed():
    tailored = ORIGINAL + "\nCandidate for the Developer 2 role"
    assert resume_honesty_check(tailored, ORIGINAL, "Developer 2")["check_numbers"] == []
    assert resume_honesty_check(tailored, ORIGINAL)["check_numbers"] == ["2"]


def test_flags_go_away_after_the_line_is_fixed():
    check = {"check_skills": ["AWS", "Kubernetes"], "check_numbers": ["35%"]}
    assert recheck_after_edit(check, ORIGINAL + "\n- Learning AWS") == {"check_skills": ["AWS"], "check_numbers": []}


def test_tailor_and_edit_endpoints_return_the_check():
    resume = client.post("/api/resumes/text", json={"name": "Honesty", "text": RESUME}).json()
    posting = client.post("/api/postings/text", json={"text": POSTING}).json()
    t = client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()
    # The offline writer only reorders what is in the resume, so nothing is flagged.
    assert t["check_skills"] == [] and t["check_numbers"] == []
    assert get_store().get(TAILORED, t["id"])["check_skills"] == []

    # Pretend the model invented a skill, then the user removes that line.
    get_store().update(TAILORED, t["id"], {"check_skills": ["Kubernetes"], "check_numbers": ["35%"]})
    edited = client.put(f"/api/tailored/{t['id']}", json={"text": t["tailored_resume"]}).json()
    assert edited["check_skills"] == [] and edited["check_numbers"] == []


# ---- 8 Dec 2026: what a model writes around the resume ---------------------------------------
def test_model_chatter_and_fences_are_removed_but_the_name_is_kept():
    from backend.text_generation.dependent.resume_writer import _clean_markdown

    resume = "# Alex Martin\nalex@x.com | Ottawa\n\n## Summary\nDeveloper.\n\n## Skills\nPython"
    wrapped = "Here’s your tailored resume:\n\n```markdown\n" + resume + "\n```\n\nI've emphasized Python. Let me know!"
    assert _clean_markdown(wrapped) == resume
    assert _clean_markdown(resume + "\n\n---\n\nNote: I removed the photo.") == resume
    # No "# " title: "## Summary" must not cut off the name and contact line
    no_title = "Alex Martin\nalex@x.com | Ottawa\n\n## Summary\nDeveloper."
    assert _clean_markdown(no_title) == "# " + no_title


def test_an_answer_that_is_not_a_resume_falls_back_to_the_template(monkeypatch):
    from backend.text_generation.dependent import resume_writer

    class Refuses:
        def describe(self):
            return {"provider": "fake", "model": "m"}

        def generate(self, system, prompt):
            return "I cannot help with that."

    monkeypatch.setattr(resume_writer, "get_llm", lambda provider=None: Refuses())
    out = resume_writer.tailor_resume("# Alex\nalex@x.ca\n## Skills\nPython, SQL", "Job Title: Developer\nPython")
    assert out["llm"]["provider"] == "stub" and "did not look like a resume" in out["warning"]
    assert out["tailored_resume"].startswith("# Alex")
