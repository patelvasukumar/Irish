"""
Draw the sample job-posting screenshot used in demo step 3 (C3 image recognition)
and in the OCR tests:  data/postings/sample_posting_screenshot.png

    python -m scripts.make_demo_screenshot

The posting is made up (own work); it looks like a job-board page so the OCR has
a header bar, a title, a company line and bullet lists to read.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "postings" / "sample_posting_screenshot.png"

TITLE = "Junior Data Analyst"
COMPANY = "Northern Lights Analytics"
LOCATION = "Toronto, Ontario  -  Hybrid  -  Full-time"
SECTIONS = [
    ("About the role", [
        "Northern Lights Analytics helps Canadian retailers understand their customers.",
        "You will join a small data team and turn sales data into clear reports.",
    ]),
    ("What you will do", [
        "Write SQL queries against our PostgreSQL data warehouse",
        "Clean and analyze data with Python, Pandas and NumPy",
        "Build Power BI and Tableau dashboards for store managers",
        "Automate weekly reports and share findings with the team",
    ]),
    ("What we are looking for", [
        "Diploma or degree in Computer Science, Statistics or a related field",
        "Experience with Excel, SQL and Python",
        "Basic knowledge of statistics and data visualization",
        "Git and Agile experience is an asset",
        "Strong communication and problem solving skills",
    ]),
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw() -> Path:
    width, height = 1100, 1250
    img = Image.new("RGB", (width, height), "#f3f5f8")
    d = ImageDraw.Draw(img)
    # Job-board header bar
    d.rectangle([0, 0, width, 70], fill="#1f3a5f")
    d.text((30, 20), "CanadaJobs Board", font=_font(26, True), fill="white")
    d.text((width - 260, 25), "Sign in   |   Post a job", font=_font(18), fill="#d6e2f0")
    # Posting card
    d.rounded_rectangle([30, 100, width - 30, height - 30], radius=14, fill="white", outline="#d7dde5")
    y = 130
    d.text((60, y), TITLE, font=_font(38, True), fill="#111827")
    y += 60
    d.text((60, y), COMPANY, font=_font(24, True), fill="#1f3a5f")
    y += 38
    d.text((60, y), LOCATION, font=_font(20), fill="#4b5563")
    y += 50
    d.line([60, y, width - 60, y], fill="#e5e7eb", width=2)
    y += 25
    for heading, lines in SECTIONS:
        d.text((60, y), heading, font=_font(26, True), fill="#111827")
        y += 45
        bullet = heading != "About the role"
        for line in lines:
            d.text((80 if bullet else 60, y), ("-  " if bullet else "") + line, font=_font(21), fill="#1f2937")
            y += 36
        y += 22
    d.text((60, height - 80), "Posted 2 days ago  -  Apply before 31 December 2026", font=_font(18), fill="#6b7280")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, optimize=True)
    return OUT


if __name__ == "__main__":
    print("Saved", draw())
