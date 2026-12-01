"""Regression tests for the 24 Nov 2026 bug report (one test group per bug number)."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.graph_rag.independent.skill_graph import SkillGraph
from backend.main import app
from backend.text_recognition.independent.skill_extractor import (
    analyse_document,
    clip_text,
    extract_skills,
    guess_title_and_company,
    normalize_province,
)

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")


# ---- Bug 4: titles are clipped at a word boundary ---------------------------
def test_bug4_title_not_cut_mid_word():
    long_line = "Senior Data Engineer to build Kubernetes platforms and mentor the team " * 3
    title = guess_title_and_company(long_line)["title"]
    assert len(title) <= 120
    # The cut lands on a space, so the last word is whole (not "Kubern" or "Pand").
    assert long_line.startswith(title) and long_line[len(title)] == " "


def test_bug4_clip_text_keeps_short_text():
    assert clip_text("Data Analyst", 120) == "Data Analyst"


# ---- Bug 5: nice-to-have skills are not required -----------------------------
def test_bug5_nice_to_have_not_required():
    text = "Backend Developer at Acme\nRequired: Python, SQL\nNice to have: React, TypeScript\n"
    result = analyse_document(text, "posting")
    assert "Python" in result["skills"] and "SQL" in result["skills"]
    assert "React" not in result["skills"] and "TypeScript" not in result["skills"]
    assert set(result["optional_skills"]) == {"React", "TypeScript"}


def test_bug5_nice_to_have_section_ends_at_blank_line():
    text = "Nice to have:\nReact\n\nWe need Python every day."
    result = analyse_document(text, "posting")
    assert "Python" in result["skills"] and "React" not in result["skills"]


# ---- Bug 6: common skills are detected ---------------------------------------
def test_bug6_common_skills_detected():
    found = extract_skills("We use Kafka, Spark, Airflow and pytest every day.")
    for skill in ("Kafka", "Apache Spark", "Airflow", "pytest"):
        assert skill in found, skill


# ---- Bug 7: a GitHub link is not the Git skill --------------------------------
def test_bug7_github_is_not_git():
    assert "Git" not in extract_skills("Portfolio: https://github.com/someone")
    assert "Git" in extract_skills("Experienced with git branching")


# ---- Bug 8: role guess ----------------------------------------------------------
def test_bug8_data_engineer_not_analyst():
    role = SkillGraph().skills_for_title("Senior Data Engineer")
    assert role["title"] == "Data Engineer"


def test_bug8_single_generic_word_is_not_a_role():
    assert SkillGraph().skills_for_title("Data")["title"] is None


# ---- Bug 12: province stored as a full name -----------------------------------
def test_bug12_province_code_becomes_full_name():
    assert normalize_province("ON") == "Ontario"
    assert normalize_province("qc") == "Quebec"
    assert normalize_province("Ontario") == "Ontario"
    assert normalize_province("  ") is None


# ---- Bug 1, 2, 10, 11: apply flow ---------------------------------------------
def _tailored_for_maple_posting() -> str:
    r = client.post("/api/resumes/upload", files={"file": ("resume.txt", RESUME.encode(), "text/plain")})
    resume_id = r.json()["id"]
    posting_id = client.post("/api/postings/text", json={"text": POSTING}).json()["id"]
    r = client.post("/api/tailor", json={"resume_id": resume_id, "posting_id": posting_id})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_bug1_applying_twice_reuses_the_same_job():
    first = client.post("/api/apply", json={"tailored_id": _tailored_for_maple_posting()}).json()
    second = client.post("/api/apply", json={"tailored_id": _tailored_for_maple_posting()}).json()
    assert second["already_applied"] is True
    assert second["job"]["id"] == first["job"]["id"]


def test_bug2_login_for_another_company_is_refused():
    tailored_id = _tailored_for_maple_posting()
    other = client.post("/api/credentials", json={
        "company": "Other Company", "site_url": "https://careers.other.example.com/",
        "username": "me", "password": "secret", "permission_to_apply": True,
    }).json()
    r = client.post("/api/apply", json={"tailored_id": tailored_id, "credential_id": other["id"]})
    assert r.status_code == 400
    assert "Other Company" in r.json()["detail"]


def test_bug2_login_for_the_same_company_is_accepted():
    tailored_id = _tailored_for_maple_posting()
    maple = client.post("/api/credentials", json={
        "company": "Maple Software", "site_url": "https://careers.maple.example.com/",
        "username": "me", "password": "secret", "permission_to_apply": True,
    }).json()
    r = client.post("/api/apply", json={"tailored_id": tailored_id, "credential_id": maple["id"]})
    assert r.status_code == 200, r.text


def test_bug11_no_link_falls_back_to_login_site():
    tailored_id = _tailored_for_maple_posting()
    maple = client.post("/api/credentials", json={
        "company": "Maple Software", "site_url": "https://careers.maple.example.com/",
        "username": "me", "password": "secret", "permission_to_apply": True,
    }).json()
    body = client.post("/api/apply", json={"tailored_id": tailored_id, "credential_id": maple["id"]}).json()
    assert body["open_url"] == "https://careers.maple.example.com/"


def test_bug10_unknown_company_is_not_a_placeholder():
    from backend.job_tracker.dependent.tracker_service import add_job

    job = add_job({"title": "Analyst"})
    assert job["company"] is None


# ---- Save / download: the chosen format is the file type --------------------
def test_save_uses_the_selected_format():
    tailored_id = _tailored_for_maple_posting()
    for fmt in ("txt", "docx", "pdf"):
        r = client.post(f"/api/tailored/{tailored_id}/save", json={"format": fmt, "file_name": f"check_{fmt}"})
        assert r.status_code == 200, r.text
        assert r.json()["saved"].endswith(f"check_{fmt}.{fmt}"), r.json()


def test_pdf_lines_stay_on_the_page_in_order():
    import tempfile
    from pypdf import PdfReader
    from configuration.local_save import _write_pdf

    out = Path(tempfile.mkdtemp()) / "order.pdf"
    _write_pdf(out, "## Summary\nFirst line of summary.\n\n## Skills\n- Python\n- SQL\n")
    text = "\n".join(p.extract_text() for p in PdfReader(str(out)).pages)
    assert text.index("Summary") < text.index("First line") < text.index("Skills") < text.index("Python")
