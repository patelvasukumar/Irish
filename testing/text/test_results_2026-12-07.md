# Irish test results (2026-12-07)

Full test of the web app in a real browser (Google Chrome, driven by Playwright), every screen and every demo step,
plus the automated tests. 8 problems were found and fixed, and 2 parts of the final proposal that were missing were
built (Gmail API mailbox, job site check).

| Check | Result |
| --- | --- |
| Automated tests (`python -m pytest testing/unit_tests -q`) | **158 passed**, 0 failed, 0 skipped (with PostgreSQL 16 + pgvector) |
| Browser test of the demo (`python -m testing.e2e.run_browser_demo`) | **25 / 25 checks passed, 2 rounds in a row** (proposal B10) |
| Demo check (`python -m scripts.demo_check`) | 12 OK, 5 WARN, 0 FAIL (WARN = fallbacks on the test computer, see below) |
| Frontend type check and lint (`npx tsc --noEmit`, `npx eslint .`) | 0 errors, 0 warnings |
| Data store | Every flow run twice: on the local JSON file and on PostgreSQL (C5) |
| Screen sizes | Desktop 1366 × 900 and phone 390 × 844 |

Screenshots: [testing/photo/2026-12-07/](../photo/2026-12-07/)

## Problems found and fixed

| # | Where | Problem | Fix | Test |
| --- | --- | --- | --- | --- |
| 1 | Semantic match | When the embedding model could not be downloaded (no internet, or a blocked network such as a school Wi-Fi on demo day), **every** resume upload, job posting and match waited about 40 seconds while the download was tried again. The same wait happened during the first download of the model. | The model loads in the background when the backend starts. A failed load is remembered for 10 minutes, and no request waits while the model loads. Settings shows the real state ("loading", "ready" or why it is off). | `test_fixes_2026_12_07.py` (4) |
| 2 | Apply agent (C9) | When the agent's browser window closed right after it submitted (or `APPLY_KEEP_OPEN_MINUTES=0`), the app never showed "Submitted – moved to the Job Tracker", the card stayed in Application progress, and **Mark as submitted** then failed with "already submitted". | The Tailor screen watches for "submitted" itself, instead of the agent panel that disappears with the window. | Browser test, step "application submitted" |
| 3 | Graph RAG (C4) | The same job saved more than once (read again for a new application, or once from its link and once as text) was learned as several postings. Two copies made **every** skill of that one job "asked together in 2 job postings" with every other skill: 74 "related skills" instead of 12, all sent to the resume writer. | One learned posting per job (same company + title, else same link). Old duplicates are removed from Neo4j / the in-memory graph when the backend starts and by `python -m scripts.setup_neo4j`. | `test_fixes_2026_12_07.py` (3), `test_graph_rag.py` |
| 4 | Tailor, step 2 | "You may have applied to this job already" only worked when the embedding model was loaded. | Exact matches (same link, or same company and title) are always found, also against jobs added by hand or from an email. | `test_fixes_2026_12_07.py` (2) |
| 5 | Submit → Tracker | Applying to a job that was already in the tracker (e.g. added by hand) kept the old row without the posting link and the resume used. | The tracker row keeps its history and fills in the link, city, province and resume it did not have. | `test_fixes_2026_12_07.py` (1) |
| 6 | Tab bar (web, phone width) | The labels were cut at the bottom ("Loains", "Historv"). | A little more height for the tab bar on the web. | Screenshot `18_phone_tracker.png` |
| 7 | Job page, Settings | Opened from their link (a refreshed browser tab), these pages had no back arrow and no tab bar, so there was no way back in the app. | A back arrow to the Tracker / home appears when there is no page to go back to. | Browser check (4 cases) |
| 8 | History delete (`configuration/local_delete.py`) | A file name was used as a pattern: `DELETE /api/history?target=*` deleted **every** saved resume, and `*.pdf` every PDF. | Only an exact file name, or the word `all`, deletes. | `test_fixes_2026_12_07.py` (1) |

Also found: on the lead's laptop the `.venv` (Python 3.14) did not have `fastembed`, so semantic match was always off
there. It installs fine on Windows with Python 3.14 — run `pip install -r requirements.txt` again after pulling.

## Proposal items that were missing, now built

| Proposal | What was missing | Built | Test |
| --- | --- | --- | --- |
| C7 "Gmail API (read-only)", reference [10] | The mailbox was read with IMAP only | `MAILBOX_PROVIDER=auto` uses the Gmail API with the `gmail.readonly` scope after `python -m scripts.setup_gmail`; IMAP still works. Each email is fetched raw and read by the same code as IMAP; only subject, sender, time and a link are saved (R9) | `test_fixes_2026_12_07.py` (3) |
| Flow step 9 / B7: "It also checks the application page on company websites such as Workday" | Only the email fallback of risk R7 | **Check job site** on a job: signs in with the saved login (only with permission), opens Workday *Candidate Home* or the site's "My applications" page, reads the job's status and moves it forward only. The demo website got a *My applications* page | `test_site_check.py` (7, one in a real browser) |
| B10: "all demo steps pass twice in a row" | Only checked by hand | `testing/e2e/run_browser_demo.py` clicks through every demo step, two rounds, with its own empty data | 25 checks × 2 |

## Screens and steps tested in the browser

| Screen | What was checked |
| --- | --- |
| Tailor 1 | Choose resume popup: upload a file, use the profile, the popup closes and the resume shows with its skills |
| Tailor 2 | Job posting from a link (demo website), as text, and from a screenshot (OCR confidence 94.6 %) |
| Tailor 3 | Score, matching / missing skills, related skills from the graph, closest role |
| Tailor 4 | Tailored resume written, saved as PDF, DOCX and TXT in `history/<company>/`; cover letter written |
| Tailor 5 | "I am applying now" → Mark as submitted → Tracker; apply agent on the demo website: signs in, asks for missing answers, never guesses legal or "I agree" questions, "is this correct?" after each section, asks before Submit, saved answers reused next time |
| Application progress | Reopening the app brings back the application in progress at the same step |
| Tracker | Newest first, add job by hand, test email → Interview in progress, filters (status, company, city, province, time), search, follow-up reminder after 10 days and the follow-up email, stop / start the tracker |
| Job page | Notes, resume used, emails in time order, wrong-job relink button, status by hand, Successful → ZIP / stop / delete (asks to confirm and offers the ZIP first), job site check |
| Logins | Add with permission; the password is never sent back and is encrypted in the data file |
| Profile | Save, resume preview, used as the resume when there is none |
| History | Files grouped by company, download |
| Settings | Backend connected and the state of every component |
| Phone size | No sideways scrolling on the 5 tabs |

## Demo check on the test computer

```
[OK  ] Backend: Irish at http://127.0.0.1:8000
[WARN] C2 model: stub - template
[OK  ] C3 OCR engine: tesseract 5.3.4 (PATH)
[WARN] C4 graph: in-memory (start Neo4j to use the real graph)
[OK  ] C5 data store: postgresql
[WARN] C7 mailbox: not set up (test emails only)
[WARN] Semantic match: off (BAAI/bge-small-en-v1.5 unavailable: Could not load model ... from any source.)
[OK  ] C3 screenshot: Junior Data Analyst at Northern Lights Analytics, 12 skills, OCR confidence 94.6%
[OK  ] C1 link: Junior Full Stack Developer at Maple Software (json-ld)
[OK  ] C1 resume: 18 skills found
[OK  ] C1+C4 match: score 67, matched 12, missing 6, related 12 from the in-memory graph
[WARN] C2 tailor: written by stub - template
[OK  ] History: saved history/Maple_Software/demo_check_resume.txt
[OK  ] C7 tracker: status -> Interview in progress (sorted by rules)
[OK  ] C7+C8 job site: signed in, the site says "Interview scheduled" -> Interview in progress
[OK  ] C4 graph size: 83 skills, 80 relations, 2 postings learned
[OK  ] C8 logins: 1 saved login(s); demo site: http://127.0.0.1:8000/demo-site/

12 OK, 5 WARN, 0 FAIL
```

The WARN lines are fallbacks on the test computer (no AI model, no Neo4j, no mailbox, no model download). On a team
laptop with Ollama, Neo4j and the mailbox set up they should be OK.

## Not covered

- A real Gmail sign-in (needs the team's Google Cloud OAuth client); the Gmail API code is tested with a fake client.
- A real Workday *Candidate Home* page (needs a real application and account); the status reader is tested on
  Workday-style page text and on the demo website.
- Real Ollama / Groq / Gemini / Claude API calls and Neo4j Desktop (tests use fakes so they run offline).
- The Android and iOS apps (out of scope for the demonstration, as in the proposal).
