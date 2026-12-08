"""
C3 Image recognition: OCR helpers, the portable Tesseract in tools/tesseract,
and the full flow - job posting from a screenshot, resume from a photo and
from a scanned PDF. The end-to-end tests run real Tesseract and are skipped
when it is not installed.
"""
import dataclasses
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

import configuration.settings as settings_module
from backend.api.dependent import resume_routes
from backend.image_recognition.independent.ocr import (
    tessdata_dir_for,
    tesseract_version,
    words_to_text,
)
from backend.main import app
from configuration.settings import settings

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]
SCREENSHOT = ROOT / "data" / "postings" / "sample_posting_screenshot.png"
RESUME_TEXT = (ROOT / "data" / "resumes" / "sample_resume.txt").read_text(encoding="utf-8")

needs_tesseract = pytest.mark.skipif(
    tesseract_version(settings.tesseract_cmd) is None, reason="Tesseract OCR is not installed"
)


# ---- pure helpers ---------------------------------------------------------------
def test_words_to_text_rebuilds_lines_and_drops_noise():
    data = {
        "text": ["Junior", "Developer", "", "|||", "Python", "and", "SQL"],
        "conf": ["96", "91", "-1", "12", "88", "90", "93"],
        "block_num": [1, 1, 1, 1, 2, 2, 2],
        "par_num": [1, 1, 1, 1, 1, 1, 1],
        "line_num": [1, 1, 1, 1, 1, 1, 1],
    }
    text, confidence, words = words_to_text(data)
    assert text == "Junior Developer\n\nPython and SQL"  # low-confidence '|||' is dropped
    assert words == 5 and confidence == pytest.approx(91.6)


def test_tessdata_dir_is_found_next_to_the_portable_exe(tmp_path):
    exe = tmp_path / "tesseract" / "tesseract.exe"
    (exe.parent / "tessdata").mkdir(parents=True)
    exe.write_bytes(b"")
    assert tessdata_dir_for(str(exe)) == str((exe.parent / "tessdata").resolve())
    assert tessdata_dir_for("") is None


def test_settings_use_the_portable_tesseract_inside_the_project(tmp_path, monkeypatch):
    portable = tmp_path / "tools" / "tesseract"
    portable.mkdir(parents=True)
    monkeypatch.setattr(settings_module, "BUNDLED_TESSERACT_DIR", portable)
    assert settings_module._default_tesseract_cmd() == ""  # nothing there yet -> PATH
    (portable / "tesseract.exe").write_bytes(b"")
    assert settings_module._default_tesseract_cmd() == str(portable / "tesseract.exe")


def test_missing_tesseract_gives_a_clear_503(monkeypatch):
    monkeypatch.setattr(resume_routes, "settings",
                        dataclasses.replace(settings, tesseract_cmd=str(ROOT / "no" / "tesseract.exe")))
    r = client.post("/api/postings/image", files={"file": ("posting.png", SCREENSHOT.read_bytes(), "image/png")})
    assert r.status_code == 503
    assert "setup_tesseract" in r.json()["detail"]


def test_not_an_image_is_refused():
    r = client.post("/api/postings/image", files={"file": ("posting.txt", b"hello", "text/plain")})
    assert r.status_code == 415
    r = client.post("/api/postings/image", files={"file": ("broken.png", b"not really a png", "image/png")})
    assert r.status_code in (422, 503)


# ---- end to end with real Tesseract ---------------------------------------------------
def _text_image(text: str, width: int = 1000) -> Image.Image:
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 22)
    except OSError:
        try:
            font = ImageFont.truetype("arial.ttf", 22)
        except OSError:
            font = ImageFont.load_default()
    lines = text.splitlines()
    img = Image.new("RGB", (width, 40 + 32 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((30, 20 + 32 * i), line, font=font, fill="black")
    return img


@needs_tesseract
def test_job_posting_from_screenshot_demo_step_3():
    r = client.post("/api/postings/image", files={"file": (SCREENSHOT.name, SCREENSHOT.read_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    posting = r.json()
    assert posting["source"] == "image"
    assert posting["title"] == "Junior Data Analyst"
    assert posting["company"] == "Northern Lights Analytics"
    assert posting["city"] == "Toronto"
    assert posting["ocr_confidence"] > 70
    for skill in ("SQL", "Python", "Pandas", "PostgreSQL", "Excel", "Data Visualization"):
        assert skill in posting["analysis"]["skills"], skill

    # The OCR posting goes through the rest of the flow like any other posting.
    resume = client.post("/api/resumes/text", json={"name": "sample", "text": RESUME_TEXT}).json()
    match = client.post("/api/match", json={"posting_id": posting["id"], "resume_id": resume["id"]}).json()
    assert "SQL" in match["matched"] and "Pandas" in match["missing"]


@needs_tesseract
def test_health_reports_the_ocr_engine():
    assert client.get("/api/health").json()["ocr"].startswith("tesseract 5")


@needs_tesseract
def test_resume_from_a_photo():
    buf = io.BytesIO()
    _text_image(RESUME_TEXT).save(buf, format="PNG")
    r = client.post("/api/resumes/upload", files={"file": ("resume_photo.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    resume = r.json()
    assert resume["source"] == "image" and resume["ocr_confidence"] > 60
    assert {"Python", "React", "PostgreSQL", "Git"} <= set(resume["analysis"]["skills"])


@needs_tesseract
def test_scanned_pdf_resume_is_read_with_ocr():
    buf = io.BytesIO()
    _text_image(RESUME_TEXT).save(buf, format="PDF")  # a PDF page that is only a picture
    r = client.post("/api/resumes/upload", files={"file": ("scanned_resume.pdf", buf.getvalue(), "application/pdf")})
    assert r.status_code == 200, r.text
    resume = r.json()
    assert resume["source"] == "image" and resume["ocr_pages"] == 1
    assert "Python" in resume["analysis"]["skills"]


# ---- 8 Dec 2026: photos taken sideways or upside down; unreadable pictures --------------------
@needs_tesseract
@pytest.mark.parametrize("angle", [90, 180, 270])
def test_screenshot_turned_sideways_or_upside_down_is_read(angle):
    turned = Image.open(SCREENSHOT).rotate(angle, expand=True)
    buf = io.BytesIO()
    turned.save(buf, "PNG")
    r = client.post("/api/postings/image", files={"file": ("turned.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Junior Data Analyst" and r.json()["ocr_confidence"] > 70


def test_text_read_with_very_low_confidence_is_not_used(monkeypatch):
    guess = {"text": " ".join(["xq", "lorem", "zz"] * 10), "confidence": 41.0, "words": 30, "psm": 6,
             "width": 800, "height": 600}
    monkeypatch.setattr(resume_routes, "image_to_text", lambda *a, **k: guess)
    for path in ("/api/postings/image", "/api/resumes/upload"):
        r = client.post(path, files={"file": ("blurry.png", SCREENSHOT.read_bytes(), "image/png")})
        assert r.status_code == 422 and "could not be read clearly" in r.json()["detail"], (path, r.text)
