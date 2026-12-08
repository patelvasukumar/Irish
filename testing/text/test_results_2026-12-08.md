# Test results: 8 Dec 2026 (after merging all branches into main)

**Code tested:** `main` after merging `chaitanya`, `kavyavasani`, `harpreet` and `dhruv-ui-redesign`, plus the fixes listed below
**Checked against:** the Final Proposal (components C1-C8, flow steps 1-12, demo steps 1-8, build items B1-B11)
**Setups:** Python 3.12 and 3.13; local JSON store and PostgreSQL 16 with pgvector; stub model and an Ollama-compatible
test server that answers clean, chatty, broken and empty; web app (Expo export) at desktop, tablet and phone size

## Summary

| # | Check | Result |
|---|---|---|
| 1 | Unit tests, Python 3.12 + PostgreSQL (`TEST_DATABASE_URL` set) | **223 passed**, 0 skipped |
| 2 | Unit tests, Python 3.13 + JSON store | 218 passed, 5 skipped (need PostgreSQL) |
| 3 | Frontend: `npm test`, `npx tsc --noEmit`, `npm run lint`, `npm run build:web` | 38 passed, no type or lint errors, build OK |
| 4 | Browser test of the demo (`testing.e2e.run_browser_demo`), B10 "twice in a row" | **25/25 and 25/25** |
| 5 | `scripts.demo_check` with PostgreSQL and an AI model | 15 OK, 2 WARN (Neo4j off, no mailbox), 0 FAIL |
| 6 | `scripts.load_sample_data --emails` (new, B3) | 28 OK, 0 FAIL |
| 7 | Every screen at 1440, 820 and 390 px wide | No console errors, nothing wider than the screen |
| 8 | Exploratory API and screen tests with good and bad input | 21 problems found, all fixed (below) |

## Problems found and fixed

| # | Area | Problem | Fix |
|---|---|---|---|
| 1 | Test | Browser demo test failed 7 of 25 checks after the UI redesign (button and field names changed) | Test uses the new names |
| 2 | C2 | Anthropic API: Haiku 5.5 (the default model) answers 400 to `temperature`, so every request fell back to the template | No sampling parameters; room for thinking in `max_tokens`; refusal and cut-off answers are clear errors |
| 3 | C2 | Groq `llama-3.1-8b-instant` (shut down 16 Aug 2026) and Gemini `gemini-2.0-flash` (shut down 1 Jun 2026) were the defaults (test report 7 Dec, item 3) | Defaults `openai/gpt-oss-20b` and `gemini-flash-latest`; a 404 names the `.env` line to change |
| 4 | Settings | An empty `NAME=` line in `.env` stopped the backend or saved resumes into the wrong folder | Empty means the default; a wrong number names the line |
| 5 | History | `Hydro-Québec` was saved as `Hydro-Qubec`; `CON` / `NUL` names fail on Windows | Accents become plain letters; reserved names get a suffix |
| 6 | History | PDF printed `?` for en dashes, curly quotes and bullets (`2022 ? 2024`) | Typographic marks become plain ones; `•` lines are bullets |
| 7 | Tracker | `Ont.`, `Qué.`, `B.C.` showed as separate provinces in the filter | Short and French province names are stored as the full name |
| 8 | Tracker | `Montréal` and `Montreal` were two cities; search for `developpeur` missed `Développeur` | City filter and search ignore accents |
| 9 | C1 | City of a posting came from list order, not the text (`Location: Kanata` + `offices in Toronto` gave Toronto) | The `Location:` line wins; 40 more Canadian cities |
| 10 | Tracker | A job title of only spaces made a blank row | Stored as *Untitled role* |
| 11 | C7 | French emails from Quebec employers were ignored | French rules for applied / interview / rejected / offer |
| 12 | C7 | LinkedIn mail used "LinkedIn" as the company; recruiter mail made new tracker rows | Company comes from the subject; unsure emails only join existing jobs when no AI model can confirm them |
| 13 | C7 | A company named `B` matched every email with a "b" in it (risk R8) | Whole-word match |
| 14 | C7 | Gmail API read the user's own sent mail and drafts | Received mail only, like the IMAP inbox |
| 15 | C7 | A job alert could reach the AI model and be read as an interview | Job board alerts never go to the model |
| 16 | C2 | A resume with no `# Name` line lost the name and contact line; a refusal ("I cannot help with that.") was saved as the resume | Name line kept; answers that are not a resume use the template |
| 17 | C2 | Cover letter kept "Let me know if you'd like changes"; a skill the resume does not list was not flagged if the job did not ask for it | Remark removed; any such skill is flagged |
| 18 | C8 | An edit with an empty password replaced the saved password with an empty one | Empty fields keep the saved value |
| 19 | C1 | Workday links: "The job site returned HTTP 429" (bug report 2026-12-01) | Retry with a plain User-Agent, then a real browser (Playwright, flow step 2); clear "paste the text" message otherwise |
| 20 | C9 | `--no-sandbox` warning bar in the apply agent's Chrome (test report 7 Dec, item 10) | Chrome's normal sandbox on Windows and macOS |
| 21 | C3 | A posting photo taken sideways was read as nonsense and saved | Other ways up are tried; reads under 55% confidence are refused |

Also: the Neo4j title query sorts by its returned column (it could fall back to the in-memory graph); the profile resume
skips empty bullets; only `http(s)` links are kept for an email.

## Proposal items added

- **B3 sample data:** 5 sample resumes, 10 job postings (+ the screenshot) and 12 test emails in English and French, and
  `python -m scripts.load_sample_data` that loads and checks them all (unit tests read every file too).
- **Flow step 2:** a job link the plain request cannot read is opened with Playwright.
- `docs/proposal/` now holds the final proposal next to the initial one.

## Not tested here

- Real Neo4j server (the Neo4j code ran against a fake driver; the in-memory graph ran for real).
- Real Ollama, Groq, Gemini and Anthropic accounts, Gmail API and Google Cloud Storage (request and answer formats were
  tested with fakes).
- The semantic match model download (blocked on the test machine; the app ran on without it, as designed).
- The real Workday site from the 1 Dec bug report (no network access to it from the test machine).
- Windows itself: the Windows-only changes (Chrome sandbox, reserved file names) are written for Windows and tested on Linux.

## Open points for the team

- The Tracker screen now shows Dhruv's *Application overview* cards and Chaitanya's status row (TR-14). Both work; keep
  one if it looks repeated.
- The proposal names Sentence-Transformers `all-MiniLM-L6-v2` for embeddings; the app uses `BAAI/bge-small-en-v1.5`
  through fastembed (no PyTorch). The fit score limits are tuned for it, so changing the model needs new limits. The
  report should say why.
