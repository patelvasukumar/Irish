# Irish test results (2026-12-04)

137 automated tests passed, 0 failed, 0 skipped, including PostgreSQL with pgvector and the apply agent in a
real (headless) Chrome. Run on Linux with Python 3.13; the team laptops run the same code on Windows with Python 3.14.

```
python -m pytest testing/unit_tests -q
137 passed in 60.0s
```

## What changed in this round

| Area | Change | Tests |
| --- | --- | --- |
| C3 Image recognition | Portable Tesseract 5.4 in `tools/tesseract`, found automatically (it was "not installed", so screenshots failed). One OCR pass, layout fallback, low-confidence words dropped. Resume photos and scanned PDFs are read too | `test_image_recognition.py` (9) |
| C1 Text recognition | Title and company read correctly from job-board screenshots (menu bar skipped, company on its own line) | `test_image_recognition.py` |
| C7 + C2 Email sorting | The LLM sorts an email when the rules are unsure; private emails never reach the model | `test_email_sorter.py` (10) |
| C2 Text generation | Claude API provider (named in the proposal) | `test_llm_providers.py` (4) |
| C8 Credential manager | Demo test website at `/demo-site`; the agent signs in with the saved login and applies | `test_demo_site.py` (3) |
| C4 / C5 / cloud | `neo4j`, `psycopg` and `google-cloud-storage` installed in the project's `.venv` (Neo4j was set in `.env` but its driver was missing, so the in-memory graph was used) | `test_graph_rag.py`, `test_store.py`, `test_cloud_copy.py` |

## Tests per file

| File | Tests | Covers |
| --- | --- | --- |
| test_api_flow.py | 5 | Upload → posting → match → tailor → save → apply → tracker |
| test_applications.py | 10 | Application progress, resume picker, submit |
| test_apply_agent.py | 14 | Apply agent rules, fake browser, real browser on a fake Workday-style site |
| test_bug_report_fixes.py | 16 | The 14 bugs from the 24 Nov 2026 report |
| test_cloud_copy.py | 3 | Google Cloud copy of saved resumes |
| test_cover_letter.py | 9 | Cover letter writer and honesty checks |
| test_demo_site.py | 3 | Demo test website, local link reading, sign-in + apply in a real browser |
| test_email_sorter.py | 10 | Rules + LLM email sorting, privacy, tracker update |
| test_followup.py | 6 | Follow-up reminders and email |
| test_graph_rag.py | 7 | Skill graph, Neo4j queries (fake driver), learning from postings |
| test_image_recognition.py | 9 | OCR helpers, portable Tesseract, screenshot → posting → match, resume photo, scanned PDF |
| test_independent.py | 7 | Skill extraction, email rules, filters |
| test_llm_providers.py | 4 | Claude API request / answer / errors, fallback without a key |
| test_mail_agent.py | 9 | Mailbox reader, HTML emails, linking emails to jobs |
| test_posting_links.py | 7 | Workday, Greenhouse, Lever, Ashby, SmartRecruiters links |
| test_resume_honesty.py | 5 | "Check before sending" for the tailored resume |
| test_semantic.py | 5 | Overall fit, best resume, duplicates, pgvector index |
| test_store.py | 8 | JSON store and PostgreSQL store |

## Demo check (`python -m scripts.demo_check`)

Run against a backend with no Ollama and no Neo4j, to show the fallbacks:

```
[OK  ] Backend: Irish at http://127.0.0.1:8000
[OK  ] C2 model: ollama - llama3.2
[OK  ] C3 OCR engine: tesseract 5.3.4 (PATH)
[WARN] C4 graph: in-memory (start Neo4j to use the real graph)
[OK  ] C5 data store: local json (temporary)
[OK  ] C3 screenshot: Junior Data Analyst at Northern Lights Analytics, 12 skills, OCR confidence 94.6%
[OK  ] C1 link: Junior Full Stack Developer at Maple Software (json-ld)
[OK  ] C1 resume: 18 skills found
[OK  ] C1+C4 match: score 67, matched 12, missing 6, related 12 from the in-memory graph
[WARN] C2 tailor: written by stub - template (Ollama is not running ... - used)
[OK  ] History: saved history/Maple_Software/demo_check_resume.txt
[OK  ] C7 tracker: status -> Interview in progress (sorted by rules)
[OK  ] C4 graph size: 83 skills, 80 relations, 2 postings learned
[OK  ] C8 logins: 0 saved login(s); demo site: http://127.0.0.1:8000/demo-site/

12 OK, 2 WARN, 0 FAIL
```

On a team laptop with Neo4j and Ollama running, both WARN lines should become OK. Run it on each laptop before the
demo (proposal B10: "all demo steps pass twice in a row").

## Not covered by automated tests

- The Windows build of Tesseract was checked for missing DLLs (it needs only Windows system DLLs) but runs only on
  Windows; `python -m scripts.demo_check` on a team laptop is the check for it.
- Real Gmail, real Neo4j Desktop, real Ollama / Groq / Gemini / Claude calls (tests use fakes so they run offline).
- Semantic match with the real embedding model (~130 MB download, not downloaded on the lead's laptop yet).
