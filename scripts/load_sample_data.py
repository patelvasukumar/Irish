"""
Load the sample data into Irish (build item B3 of the proposal) and check that every file is read.

    python -m start.backend                 (terminal 1)
    python -m scripts.load_sample_data      (terminal 2)

It sends every sample resume (data/resumes), job posting (data/postings, also the
screenshot) and, with --emails, every test email (data/emails/test_emails.json)
to the running backend - the same way the app does - so they land in whatever
store the backend uses (local JSON or PostgreSQL) and the job postings are
learned by the skill graph (in-memory or Neo4j).

For each file it prints OK / WARN / FAIL: a resume must give skills, a posting a
title, a company and skills, a test email the status written in the file. At the
end it shows the best sample resume for each posting (C1 + C4 match score).

Options:  --url http://127.0.0.1:8000   --emails (also send the test emails; they
add jobs to the tracker)   --no-match (skip the match table)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
RESUMES = ROOT / "data" / "resumes"
POSTINGS = ROOT / "data" / "postings"
EMAILS = ROOT / "data" / "emails" / "test_emails.json"
IMAGES = (".png", ".jpg", ".jpeg", ".webp")

counts = {"OK": 0, "WARN": 0, "FAIL": 0}


def report(state: str, what: str, detail: str) -> None:
    counts[state] += 1
    print(f"[{state:4}] {what}: {detail}")


def load_resumes(api: httpx.Client) -> list[dict]:
    out = []
    for path in sorted(p for p in RESUMES.iterdir() if p.suffix.lower() in (".txt", ".pdf", ".docx", *IMAGES)):
        r = api.post("/resumes/upload", files={"file": (path.name, path.read_bytes())})
        if r.status_code != 200:
            report("FAIL", f"resume {path.name}", f"HTTP {r.status_code} {r.text[:150]}")
            continue
        row = r.json()
        skills = row["analysis"]["skills"]
        report("OK" if len(skills) >= 5 else "WARN", f"resume {path.name}", f"{len(skills)} skills: {', '.join(skills[:8])}")
        out.append(row)
    return out


def load_postings(api: httpx.Client) -> list[dict]:
    out = []
    for path in sorted(p for p in POSTINGS.iterdir() if p.suffix.lower() in (".txt", *IMAGES)):
        if path.suffix.lower() == ".txt":
            r = api.post("/postings/text", json={"text": path.read_text(encoding="utf-8")})
        else:
            r = api.post("/postings/image", files={"file": (path.name, path.read_bytes())})
        if r.status_code != 200:
            report("FAIL", f"posting {path.name}", f"HTTP {r.status_code} {r.text[:150]}")
            continue
        row = r.json()
        skills = row["analysis"]["skills"]
        where = ", ".join(x for x in (row.get("city"), row.get("province")) if x) or "no city"
        detail = f"{row.get('title')} | {row.get('company')} | {where} | {len(skills)} skills"
        if not row.get("title") or not row.get("company") or len(skills) < 2:
            report("FAIL", f"posting {path.name}", detail)
        else:
            report("OK" if row.get("city") else "WARN", f"posting {path.name}", detail)
        out.append(row)
    return out


def send_emails(api: httpx.Client) -> None:
    for e in json.loads(EMAILS.read_text(encoding="utf-8")):
        expect = e.pop("expect", {})
        r = api.post("/tracker/emails", json=e)
        if r.status_code != 200:
            report("FAIL", f"email '{e['subject'][:40]}'", f"HTTP {r.status_code}")
            continue
        got = r.json()
        ok = got.get("is_job") == expect.get("is_job") and (not expect.get("is_job") or got.get("status") == expect.get("status"))
        by = got.get("classified_by") or "rules"
        detail = (f"is_job={got.get('is_job')} status={got.get('status')} "
                  f"(expected {expect.get('status') or 'not a job'}, sorted by {by})")
        # The expected answers are the rules' answers; an AI model may decide differently.
        report("OK" if ok else ("FAIL" if by == "rules" else "WARN"), f"email '{e['subject'][:40]}'", detail)


def match_table(api: httpx.Client, resumes: list[dict], postings: list[dict]) -> None:
    print("\nBest sample resume for each job posting (skill match score, C1 + C4):")
    for p in postings:
        scores = []
        for r in resumes:
            m = api.post("/match", json={"resume_id": r["id"], "posting_id": p["id"]})
            if m.status_code == 200:
                scores.append((m.json()["score"], r["name"]))
        if scores:
            score, name = max(scores)
            print(f"  {score:3d}  {(p.get('title') or '')[:40]:40}  <- {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="backend address")
    parser.add_argument("--emails", action="store_true", help="also send the test emails (adds jobs to the tracker)")
    parser.add_argument("--no-match", action="store_true", help="skip the match table")
    args = parser.parse_args()
    api = httpx.Client(base_url=args.url.rstrip("/") + "/api", timeout=180)
    try:
        health = api.get("/health").json()
    except httpx.HTTPError as exc:
        print(f"The backend is not running at {args.url} ({exc}). Start it with: python -m start.backend")
        return 2
    print(f"Backend: {health['database']} store, {health['graph']} skill graph, OCR {health['ocr']}\n")
    resumes = load_resumes(api)
    postings = load_postings(api)
    if args.emails:
        send_emails(api)
    if not args.no_match and resumes and postings:
        match_table(api, resumes, postings)
    stats = api.get("/graph/stats").json()
    print(f"\nSkill graph: {stats.get('skills')} skills, {stats.get('postings_learned')} job postings learned")
    print(f"{counts['OK']} OK, {counts['WARN']} WARN, {counts['FAIL']} FAIL")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
