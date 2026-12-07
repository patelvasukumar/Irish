"""
Check every AI component on THIS computer before the demo (the backend must be running):

    python -m start.backend          (terminal 1)
    python -m scripts.demo_check     (terminal 2)

It walks the demo script once through the API - screenshot (C3), link (C1),
match + graph (C1 + C4), tailored resume (C2), save to history, job tracker
email (C7), job site check on the demo website (C7 + C8) - prints OK / WARN /
FAIL for each step, and deletes what it created. Use --keep to keep the data,
--url for another backend address, --no-browser to skip the browser step.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT = ROOT / "data" / "postings" / "sample_posting_screenshot.png"
RESUME = ROOT / "data" / "resumes" / "sample_resume.txt"

results: list[tuple[str, str, str]] = []


def report(step: str, state: str, detail: str) -> None:
    results.append((step, state, detail))
    print(f"[{state:4}] {step}: {detail}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="backend address")
    parser.add_argument("--keep", action="store_true", help="keep the resume, postings and job it creates")
    parser.add_argument("--no-browser", action="store_true", help="skip the job site check (opens a browser)")
    args = parser.parse_args()
    base = args.url.rstrip("/")
    api = httpx.Client(base_url=base + "/api", timeout=180)
    created: dict[str, list[str]] = {"resumes": [], "postings": [], "jobs": [], "history": [], "credentials": []}

    try:
        health = api.get("/health").json()
    except httpx.HTTPError as exc:
        print(f"The backend is not running at {base} ({exc}). Start it with: python -m start.backend")
        return 2
    llm = health["llm"]
    report("Backend", "OK", f"{health['app']} at {base}")
    report("C2 model", "OK" if llm["provider"] != "stub" else "WARN", f"{llm['provider']} - {llm['model']}")
    report("C3 OCR engine", "OK" if health["ocr"] != "not installed" else "FAIL", health["ocr"])
    report("C4 graph", "OK" if health["graph"] == "neo4j" else "WARN",
           health["graph"] + ("" if health["graph"] == "neo4j" else " (start Neo4j to use the real graph)"))
    report("C5 data store", "OK", health["database"])
    report("C7 mailbox", "OK" if health["mailbox"].startswith("connected") else "WARN", health["mailbox"])
    emb = health.get("embeddings", "off")
    report("Semantic match", "OK" if emb.startswith("on") else "WARN", emb)

    try:
        # C3: job posting from a screenshot (demo step 3)
        with SCREENSHOT.open("rb") as f:
            r = api.post("/postings/image", files={"file": (SCREENSHOT.name, f, "image/png")})
        if r.status_code == 200:
            p = r.json()
            created["postings"].append(p["id"])
            report("C3 screenshot", "OK", f"{p['title']} at {p['company']}, {len(p['analysis']['skills'])} skills, "
                   f"OCR confidence {p.get('ocr_confidence')}%")
        else:
            report("C3 screenshot", "FAIL", r.json().get("detail", r.text))

        # C1: job posting from a link (the demo test website)
        r = api.post("/postings/link", json={"url": f"{base}/demo-site/"})
        if r.status_code != 200:
            report("C1 link", "FAIL", r.json().get("detail", r.text))
            return 1
        posting = r.json()
        created["postings"].append(posting["id"])
        report("C1 link", "OK", f"{posting['title']} at {posting['company']} ({posting.get('parser')})")

        # Resume upload (C1)
        with RESUME.open("rb") as f:
            resume = api.post("/resumes/upload", files={"file": (RESUME.name, f, "text/plain")}).json()
        created["resumes"].append(resume["id"])
        report("C1 resume", "OK", f"{len(resume['analysis']['skills'])} skills found")

        # Match + Graph RAG (C1 + C4)
        m = api.post("/match", json={"posting_id": posting["id"], "resume_id": resume["id"]}).json()
        report("C1+C4 match", "OK", f"score {m['score']}, matched {len(m['matched'])}, missing {len(m['missing'])}, "
               f"related {len(m['related'])} from the {m['graph_backend']} graph")

        # Tailored resume (C2)
        t = api.post("/tailor", json={"posting_id": posting["id"], "resume_id": resume["id"]})
        if t.status_code != 200:
            report("C2 tailor", "FAIL", t.text[:200])
        else:
            t = t.json()
            used = t["llm"]
            state = "OK" if used["provider"] != "stub" else "WARN"
            detail = f"written by {used['provider']} - {used['model']}"
            if t.get("warning"):
                detail += f" ({t['warning'][:120]})"
            report("C2 tailor", state, detail)
            s = api.post(f"/tailored/{t['id']}/save", json={"format": "txt", "file_name": "demo_check_resume"})
            if s.status_code == 200:
                created["history"].append(s.json()["saved"].split("/")[-1])
                report("History", "OK", f"saved history/{s.json()['saved']}")
            else:
                report("History", "FAIL", s.text[:200])

        # Job tracker agent (C7)
        job = api.post("/tracker/jobs", json={"title": "Demo Check Developer", "company": "Demo Check Labs"}).json()
        created["jobs"].append(job["id"])
        e = api.post("/tracker/emails", json={
            "subject": "Interview invitation - Demo Check Developer",
            "sender": "Demo Check Labs Careers <careers@democheck.test>",
            "snippet": "We would like to schedule a phone interview with you next week.",
        }).json()
        ok = e.get("status_changed") and e.get("status") == "Interview in progress"
        report("C7 tracker", "OK" if ok else "FAIL",
               f"status -> {e.get('status')} (sorted by {e.get('classified_by', 'rules')})")

        # Job site check (C7 + C8): sign in to the demo website and read the status there
        if args.no_browser:
            report("C7+C8 job site", "WARN", "skipped (--no-browser)")
        else:
            site = f"{base}/demo-site/"
            cred = api.post("/credentials", json={
                "company": "Maple Software (demo check)", "site_url": site, "username": "demo@maplesoftware.test",
                "password": "IrishDemo-2026", "permission_to_apply": True}).json()
            created["credentials"].append(cred["id"])
            job = api.post("/tracker/jobs", json={"title": "Junior Full Stack Developer",
                                                 "company": "Maple Software (demo check)", "url": site}).json()
            created["jobs"].append(job["id"])
            r = api.post(f"/tracker/jobs/{job['id']}/check-site")
            if r.status_code == 200:
                c = r.json()
                ok = c["status"] == "Interview in progress"
                report("C7+C8 job site", "OK" if ok else "FAIL",
                       f"signed in, the site says \"{c['site_check'].get('status_on_site')}\" -> {c['status']}")
            else:
                state = "WARN" if r.status_code == 503 else "FAIL"
                report("C7+C8 job site", state, r.json().get("detail", r.text)[:200])

        stats = api.get("/graph/stats").json()
        report("C4 graph size", "OK", f"{stats.get('skills')} skills, {stats.get('relations')} relations, "
               f"{stats.get('postings_learned')} postings learned")
        creds = [c for c in api.get("/credentials").json() if c["id"] not in created["credentials"]]
        report("C8 logins", "OK", f"{len(creds)} saved login(s); demo site: {base}/demo-site/")
    finally:
        if not args.keep:
            for jid in created["jobs"]:
                api.delete(f"/tracker/jobs/{jid}")
            for pid in created["postings"]:
                api.delete(f"/postings/{pid}")
            for rid in created["resumes"]:
                api.delete(f"/resumes/{rid}")
            for name in created["history"]:
                api.delete("/history", params={"target": name})
            for cid in created["credentials"]:
                api.delete(f"/credentials/{cid}")

    failed = [r for r in results if r[1] == "FAIL"]
    warned = [r for r in results if r[1] == "WARN"]
    print(f"\n{len(results) - len(failed) - len(warned)} OK, {len(warned)} WARN, {len(failed)} FAIL")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
