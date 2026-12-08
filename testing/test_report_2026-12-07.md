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

### 1. Automated tests after pulling the 4-7 Dec work

**Result:** Pass

- `python -m pytest testing/unit_tests -q`: **158 passed, 5 skipped**. The skipped tests need `TEST_DATABASE_URL` (PostgreSQL).
- `npm test` in `frontend/` (new Jest tests): **6 suites, 38 tests passed**.
- `npx tsc --noEmit`: no type errors.
- New Python packages installed from `requirements.txt`: playwright, neo4j, google-cloud-storage, google-api-python-client, google-auth-oauthlib.

### 2. Demo check script

**Result:** Pass (14 OK, 3 WARN, 0 FAIL)

`python -m scripts.demo_check` with the backend running gave 14 OK, 3 WARN and 0 FAIL.

- WARN, C4 graph: in-memory, because Neo4j is not started. Expected without Neo4j.
- WARN, C7 mailbox: not set up, so test emails only. Expected without Gmail or IMAP.
- WARN, C2 tailor: written by the offline template. See the next item.

### 3. Groq model `llama-3.1-8b-instant` retired

**Result:** **Problem found**, worked around locally

**Found:** the demo check's C2 step and the Tailor screen fell back to the offline writer with `groq error: Client error '404 Not Found' for url 'https://api.groq.com/openai/v1/chat/completions'`.

**Cause:** Groq no longer offers `llama-3.1-8b-instant`, the default in `.env.example` and `configuration/settings.py`. The key itself is valid, because `/openai/v1/models` returned 200.

**Workaround:** `GROQ_MODEL=openai/gpt-oss-20b` in `.env`. After a restart, `/api/health` shows `groq - openai/gpt-oss-20b`. `qwen/qwen3.8-27b` also works.

**To fix (team):** change the default model in `.env.example` and `configuration/settings.py`, so every teammate doesn't hit the same 404.

### 4. Bug #1 (24 Nov): duplicate tracker jobs

**Result:** Verified fixed

On 1 Dec this was still open in the new **Mark as submitted** flow. Retested through `/api/applications/{id}/submit` with two applications for the same posting: the same job is reused, with **1 tracker row**. `submit_application()` now calls `find_job_for_posting()`.

### 5. Bug #2 (24 Nov): login not checked against the posting

**Result:** Verified fixed

Retested through `/api/applications/{id}/open-portal` with an "Other Company" login on a Maple Software posting: **400** "The saved login is for Other Company, not for this posting (Maple Software). Choose that company's login, or apply by hand."

### 6. Bug #11 (24 Nov): no link to open when a login is chosen

**Result:** Verified fixed

Retested through `/api/applications/{id}/open-portal` with a Maple Software login on a posting with no link: `open_url` is the login's site, `https://careers.maple.example.com/`.

### 7. Greenhouse links: title had "Job Application for" in front

**Result:** Verified fixed

Found on 1 Dec with `https://job-boards.greenhouse.io/greenhouse/jobs/8214721`: the title was "Job Application for Software Engineer". Now the link is read through the Greenhouse JSON feed (`source: greenhouse`), and the result is title **Software Engineer**, company **Greenhouse**.

### 8. Workday links return HTTP 429

**Result:** **Still open**

Retested the Mitel link from the 1 Dec report:
`https://mitel.wd3.myworkdayjobs.com/mitelcareers/job/Ottawa/Junior-Full-Stack-Web-Developer_R013211?source=LinkedIn`

The new Workday reader (`backend/text_recognition/independent/ats_links.py`) builds the `/wday/cxs/...` link, but the request still fails with "The job site returned HTTP 429." The message is also still the raw HTTP code, not "blocked, paste the text". Workaround: Text or Screenshot tab. See `docs/report/bug_report_2026-12-01_workday.md`.

### 9. Auto-apply (C9) on a real job site

**Result:** Works up to sign-in; waits for the user as designed

The 1 Dec report said **Open job portal to apply** only opened the link. Now `/api/apply-agent/status` says "Ready" (Chrome found).

Tested with a Deloitte posting (`careers.deloitte.ca`, SAP SuccessFactors):
- The agent opened a new Chrome window on the job site.
- It detected the sign-in page and switched to **"Your turn in the browser"**: "The site wants you to sign in. Sign in in the browser window, then press Continue."
- After I signed in, the application page loaded ("Sign Out" visible), ready for **Continue** in step 5.

Note: SuccessFactors is not one of the sites the README lists as best supported (Workday, Greenhouse, Lever), so field filling there needs checking section by section. Nothing was submitted during the test.

### 10. Chrome shows "--no-sandbox" warning bar during auto-apply

**Result:** Low (cosmetic)

The agent's Chrome window shows "You are using an unsupported command-line flag: --no-sandbox. Stability and security will suffer." It does not stop the agent, but it looks alarming during a demo. Suggestion: start Chrome without `--no-sandbox` on Windows, or mention the bar in the demo script.
