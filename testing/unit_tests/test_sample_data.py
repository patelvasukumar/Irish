"""B3 sample data: every sample resume, job posting and test email is read as expected."""
import json
from pathlib import Path

import pytest

from backend.job_tracker.independent.email_classifier import classify_email
from backend.text_recognition.independent.skill_extractor import analyse_document

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.mark.parametrize("path", sorted((DATA / "resumes").glob("*.txt")), ids=lambda p: p.name)
def test_every_sample_resume_gives_skills(path):
    doc = analyse_document(path.read_text(encoding="utf-8"), "resume")
    assert len(doc["skills"]) >= 5


@pytest.mark.parametrize("path", sorted((DATA / "postings").glob("*.txt")), ids=lambda p: p.name)
def test_every_sample_posting_gives_title_company_city_and_skills(path):
    doc = analyse_document(path.read_text(encoding="utf-8"), "posting")
    assert doc["title"] and doc["company"] and doc["location"]["city"] and len(doc["skills"]) >= 2
    assert ":" not in doc["title"]  # the "Job Title:" / "Titre du poste :" label is not part of it


@pytest.mark.parametrize("email", json.loads((DATA / "emails" / "test_emails.json").read_text(encoding="utf-8")),
                         ids=lambda e: e["subject"][:30])
def test_every_test_email_is_sorted_as_written_in_the_file(email):
    r = classify_email(email["subject"], email["sender"], email["snippet"])
    assert r["is_job"] == email["expect"]["is_job"]
    if r["is_job"]:
        assert r["status"].value == email["expect"]["status"]
