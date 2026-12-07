# Test report: 7 Dec 2026

**Tested by:** Kavya Vasani
**Code tested:** `origin/chaitanya` at `8cd0aa4`, which includes `vasupatel` at `276415c` (Gmail API, apply agent, job site check, OCR, demo site)
**Setup:** Windows 11, Python `.venv`, Expo web at http://localhost:8081, backend at http://127.0.0.1:8000, Groq as the AI model, local JSON store
**Earlier reports:** `testing/bug_verification_2026-12-01.md`, `docs/report/bug_report_2026-12-01_workday.md`, `docs/report/bug_report_2026-12-01_auto_apply.md`

## Summary

| # | Check | Result |
|---|---|---|
| 1 | Automated tests after pulling the 4-7 Dec work | Pass |
| 2 | Demo check script | Pass (14 OK, 3 WARN, 0 FAIL) |
| 3 | Groq model `llama-3.1-8b-instant` retired | **Problem found**, worked around locally |
| 4 | Bug #1 (24 Nov): duplicate tracker jobs | Verified fixed |
| 5 | Bug #2 (24 Nov): login not checked against the posting | Verified fixed |
| 6 | Bug #11 (24 Nov): no link to open when a login is chosen | Verified fixed |
| 7 | Greenhouse links: title had "Job Application for" in front | Verified fixed |
| 8 | Workday links return HTTP 429 | **Still open** |
| 9 | Auto-apply (C9) on a real job site | Works up to sign-in; waits for the user as designed |
| 10 | Chrome shows "--no-sandbox" warning bar during auto-apply | Low (cosmetic) |

## Details
