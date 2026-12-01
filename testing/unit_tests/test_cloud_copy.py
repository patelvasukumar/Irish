"""Google Cloud copy of saved resumes (configuration folder), with a fake bucket."""
import dataclasses
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from configuration import google_cloud_delete, google_cloud_upload
from configuration.settings import settings

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
RESUME = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")
POSTING = (ROOT / "data" / "postings" / "sample_posting.txt").read_text(encoding="utf-8")


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name

    def upload_from_filename(self, path):
        assert Path(path).is_file()
        self.bucket.files[self.name] = Path(path).read_bytes()

    def delete(self):
        self.bucket.files.pop(self.name)


class FakeBucket:
    def __init__(self):
        self.files = {}

    def blob(self, name):
        return FakeBlob(self, name)

    def list_blobs(self, prefix=""):
        return [FakeBlob(self, n) for n in list(self.files) if n.startswith(prefix)]


@pytest.fixture
def cloud(monkeypatch):
    fake = FakeBucket()
    on = dataclasses.replace(settings, gcs_bucket="irish-test")
    for module in (google_cloud_upload, google_cloud_delete):
        monkeypatch.setattr(module, "settings", on)
        monkeypatch.setattr(module, "bucket", lambda: fake)
    return fake


def _tailored():
    resume = client.post("/api/resumes/text", json={"name": "Cloud", "text": RESUME}).json()
    posting = client.post("/api/postings/text", json={"text": POSTING}).json()
    return client.post("/api/tailor", json={"resume_id": resume["id"], "posting_id": posting["id"]}).json()


def test_without_a_bucket_nothing_goes_to_the_cloud():
    r = client.post(f"/api/tailored/{_tailored()['id']}/save", json={"format": "txt", "file_name": "local_only"})
    assert r.status_code == 200 and r.json()["cloud"] is None
    assert client.delete("/api/history", params={"target": "local_only.txt"}).json()["cloud_deleted"] is None


def test_saved_resume_is_copied_and_deleted_in_the_cloud(cloud):
    r = client.post(f"/api/tailored/{_tailored()['id']}/save", json={"format": "pdf", "file_name": "cloud_copy"}).json()
    assert r["cloud"] == f"gs://irish-test/resumes/{r['saved']}"
    assert cloud.files[f"resumes/{r['saved']}"].startswith(b"%PDF")

    out = client.delete("/api/history", params={"target": "cloud_copy.pdf"}).json()
    assert out["deleted"] == [r["saved"]] and out["cloud_deleted"] == [r["saved"]]
    assert cloud.files == {}


def test_cloud_error_never_stops_the_local_save(monkeypatch):
    on = dataclasses.replace(settings, gcs_bucket="irish-test")
    monkeypatch.setattr(google_cloud_upload, "settings", on)

    def broken():
        raise RuntimeError("no Google Cloud login")

    monkeypatch.setattr(google_cloud_upload, "bucket", broken)
    r = client.post(f"/api/tailored/{_tailored()['id']}/save", json={"format": "txt", "file_name": "kept_local"})
    assert r.status_code == 200
    assert r.json()["cloud"] is None and "no Google Cloud login" in r.json()["cloud_error"]
    assert client.get(r.json()["download_url"]).status_code == 200
