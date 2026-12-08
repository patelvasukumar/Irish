<p align="center"><img src="assets/logo.png" width="120" alt="Irish logo"></p>

# Irish

**AI-Powered Resume Tailoring and Job Application Agent** — CST8327 Group #1 (Lab 010)

`main` is managed by Vasu Patel. Each member works on their own branch:

| Member | Branch | Main area of work |
|---|---|---|
| Vasu Patel | `vasupatel` | Main logical part: backend logic and AI components |
| Chaitanya Patel | `chaitanya` | Screens and common components |
| Kavya Vasani | `kavyavasani` | Testing all components and the full flow |
| Harpreet Singh | `harpreet` | Fixing the problems found in testing |
| Dhruv Malan | `dhruv` | Documents, screenshots and the demo recording |

---

## Status

| Part | Status |
|---|---|
| Backend (FastAPI, all components C1–C4, C7, C8, profile) | ✅ First version |
| Frontend (Expo SDK 58 + Expo Router: web / Android / iOS) | ✅ First version — see [frontend/README.md](frontend/README.md) |
| Database: PostgreSQL (C5) | ✅ Ready — used when `DATABASE_URL` is set, local JSON file otherwise |
| Follow-up reminders (C7 + C2) | ✅ First version — reminder after 7 days with no reply, AI follow-up email |
| Cover letter generator (C2) | ✅ First version — written per job, honesty checks, saved with the application |
| Semantic match (embeddings + pgvector) | ✅ First version — overall fit, best resume, duplicate postings, similar past jobs |
| Apply agent (C9) | ✅ First version — fills the job portal in a browser window, section by section; asks for missing answers, "is this correct?" after each section, and permission before it submits |
| Graph RAG: Neo4j (C4) | ✅ Ready — used when `NEO4J_URI` is set (`python -m scripts.setup_neo4j`), in-memory skill graph otherwise; learns from saved job postings |
| Image recognition (C3) | ✅ Working — portable Tesseract 5.4 inside the project (`tools/tesseract`, found automatically); job postings from screenshots, resumes from photos and scanned PDFs |
| Email sorting with the LLM (C7 + C2) | ✅ Rules first, the configured LLM decides when the rules are unsure (`EMAIL_CLASSIFIER`) |
| Gmail API mailbox (C7) | ✅ Read-only Gmail through the Gmail API (`python -m scripts.setup_gmail`), IMAP still works |
| Job site check (C7 + C8) | ✅ **Check job site** on a job: signs in with the saved login, opens "My applications" / Workday *Candidate Home*, reads the status |
| Claude API (C2) | ✅ Optional provider `claude` (the model named in the proposal), next to Ollama / Groq / Gemini |
| Demo test website (C8) | ✅ `http://127.0.0.1:8000/demo-site/` — made-up company with a test login for demo step 7 |
| Demo check | ✅ `python -m scripts.demo_check` checks every component on this computer before the demo |
| Browser test of the demo | ✅ `python -m testing.e2e.run_browser_demo` clicks through every demo step in a real browser, twice in a row |

## Components

| ID | Component | Where | Technology (first version) |
|---|---|---|---|
| C1 | Text recognition | `backend/text_recognition` | Skill dictionary + regex, PDF/DOCX/TXT readers, job link reader (httpx + BeautifulSoup; Workday, Greenhouse, Lever, Ashby and SmartRecruiters links read from their public JSON feeds) |
| C2 | Text generation | `backend/text_generation` | **Free LLMs**: Ollama (local, default), Groq or Gemini free tier; Claude API (optional); offline template fallback |
| C3 | Image recognition | `backend/image_recognition` | Tesseract OCR 5 (pytesseract + Pillow), portable copy in `tools/tesseract` |
| C4 | Graph RAG | `backend/graph_rag` | Neo4j when configured, in-memory skill graph otherwise; learns skills asked together from saved postings |
| C5 | Data store | `backend/storage` | PostgreSQL (`DATABASE_URL`), local JSON file fallback |
| — | Semantic match | `backend/semantic_match` | fastembed `bge-small-en-v1.5` (free, offline) + pgvector, in-app search fallback |
| C7 | Job tracker agent | `backend/job_tracker` | Rules + LLM email sorting; read-only Gmail API (or IMAP) mailbox checked on a schedule; status read from the company's job site |
| C8 | Credential manager | `backend/credential_manager` | Fernet-encrypted logins, local key file only |
| C9 | Apply agent | `backend/apply_agent` | Playwright in a visible Chrome / Edge window; rule-based field matching, free LLM only for long written questions |
| — | Profile form | `backend/profile` | Builds a resume when the user has none |

Every code folder has `independent/` (pure functions/classes, testable alone) and `dependent/` (files that connect to other parts).

## Run the backend

```powershell
cd Irish
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt   # run it again after every pull: new parts add packages
copy .env.example .env          # then edit .env if needed
uvicorn backend.main:app --reload
```

Open **http://127.0.0.1:8000/docs** to try every endpoint.

### Free LLM setup (C2)

The default is **Ollama** (free, runs on the laptop, no key):

1. Install from https://ollama.com
2. `ollama pull llama3.2`
3. Keep `LLM_PROVIDER=ollama` in `.env`

Other options — set `LLM_PROVIDER` in `.env`:
- `groq` + `GROQ_API_KEY` (free key at https://console.groq.com/keys)
- `gemini` + `GEMINI_API_KEY` (free key at https://aistudio.google.com/apikey)
- `claude` + `ANTHROPIC_API_KEY` — the Claude API from Anthropic, the model named in our proposal
  (paid per use; `ANTHROPIC_MODEL`, default `claude-haiku-5-5`)
- `stub` — no AI, template only (used by the tests)

The Tailor screen also has a button per provider (Default / Ollama / Groq / Gemini / Claude / Offline).

If the chosen LLM is not reachable, the app falls back to the offline template so the demo never breaks (`LLM_FALLBACK_TO_STUB=true`). Changing the model is demo step 8: edit `configuration/settings.py` / `.env`.

### Job posting links (C1)

Workday, Greenhouse, Lever, Ashby and SmartRecruiters pages load the posting with JavaScript, so reading the page gives
almost no text. For these links Irish reads the same posting from the site's public JSON feed (no login, no key), for
example `https://{company}.wd3.myworkdayjobs.com/en-US/{site}/job/...`. Other links are read from the page (schema.org
`JobPosting` data first, then the page text, then the page's description tag). When the page is built with JavaScript
(almost no text in the plain answer) or the site blocks plain requests (Workday's HTTP 429), Irish opens the link in an
invisible browser with Playwright (flow step 2) and reads the page after it loaded; every request of that page is checked
with the same private-address rule, and a sign-in page is never taken as the posting (`POSTING_BROWSER=false` turns this
off). If nothing can be read, paste the text or upload a screenshot (risk R2).

### Honesty check for the tailored resume (C2)

Small free models sometimes add skills or results that are not true. After writing, the tailored resume is compared
with the **original** resume: any skill the original does not list and any number or percentage that is not in it is
shown on the Tailor screen as **"Check before sending"**. After you fix those lines and press **Save changes**, the
warning goes away. `POST /tailor` returns the lists as `check_skills` and `check_numbers`.

### Database setup (C5, PostgreSQL)

Optional — without it the app keeps data in `data/irish_store.json`.

1. Install PostgreSQL from https://www.postgresql.org/download/windows/ (remember the password).
2. In `.env` set `DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/irish`
3. Create the database and tables, and copy your old JSON data in:
   `python -m scripts.setup_postgres --migrate`
4. Restart the backend. `GET /api/health` shows `"database": "postgresql"`.

Tables are defined in `database/postgres_schema.sql` (one table per collection, record kept as JSONB).
Empty `DATABASE_URL` again to go back to the JSON file.

### Job tracker agent and mailbox (C7)

The agent reads one mailbox, **read-only**, in one of two ways (`MAILBOX_PROVIDER=auto` picks the Gmail API once you
have signed in, else IMAP):

**Gmail API (the proposal's way).** Irish asks Google only for `gmail.readonly`: it can read emails but can never send,
change, label or delete one.

1. Google Cloud Console → *APIs & Services* → enable the **Gmail API**.
2. *OAuth consent screen*: External, add your Gmail address as a test user.
3. *Credentials* → *Create credentials* → *OAuth client ID* → **Desktop app** → download the JSON and save it as
   `configuration/gmail_credentials.json` (git-ignored).
4. `python -m scripts.setup_gmail` — a browser window opens; sign in and allow read-only access. The token is saved in
   `configuration/.gmail_token.json` (git-ignored). To stop it, delete that file or remove Irish at
   https://myaccount.google.com/permissions.

**IMAP.** Set `IMAP_USER` and `IMAP_PASSWORD` (a Gmail **app password**) in `.env`. The mailbox is opened read-only,
so nothing is marked as read, moved or deleted.

Either way the agent checks the mailbox by itself every `MAILBOX_CHECK_MINUTES` (default 30) while the backend runs,
and also when you press **Check mailbox**. `GET /api/health` shows `"mailbox": "connected (Gmail API, read-only)"`.

- HTML-only emails (Workday, Greenhouse) are read as text to find the status.
- The company comes from the sender, including Workday senders such as `Maple @ Workday <maple@myworkday.com>`.
- An email goes to the job with the same title at that company; with no title, to the newest application there that is
  still open. A job that is not in the tracker yet is added with the title from the subject.
- Only the subject, sender, time and a link that opens the email (Gmail) are saved, never the email body (risk R9).
- `GET /tracker/state` shows when the mailbox was last checked and what was found.

**How an email is sorted (C7 + C2).** The rules decide first (fast, on the laptop). When they are not sure — job
words but no clear status, or an unknown sender — the LLM from the settings file reads the subject, the sender and a
short part of the email and answers in JSON (`is_job`, `status`). If the model is offline, the rules' answer is kept.
An email with no job words at all is never sent to the model. Set in `.env`:

- `EMAIL_CLASSIFIER=hybrid` (default) — rules, then the LLM when unsure
- `EMAIL_CLASSIFIER=llm` — the LLM for every email with a job signal
- `EMAIL_CLASSIFIER=rules` — no AI, nothing leaves the laptop
- `EMAIL_LLM_MAX_PER_CHECK=20` — at most this many model calls per mailbox check

The job's page shows "Sorted by AI (ollama:llama3.2)" next to an email the model sorted.

### Job site check (C7 + C8)

Flow step 9 of the proposal: besides the emails, the agent can look at the application on the company's own website.
On a job's page in the Tracker, **Check job site**:

1. Works only for a job with a link, and only with a saved login for that site **with permission** (Logins).
2. Opens the site in its own invisible browser (profile `data/browser_profile_tracker/`, git-ignored), signs in with
   the saved login and opens the list of your applications: Workday's *Candidate Home* (`…/userHome`), or the site's
   "My applications" link.
3. Finds this job's row, reads its status ("In Review", "Interview scheduled", "Not selected", "Offer" …) and moves the
   tracker status **forward only** — the same rule as for emails. The job page shows what the site said and when.

It only reads: it never presses Submit, changes the account or creates one. A CAPTCHA or a sign-in code stops the
check (risk R12) — the email agent still follows the job. `SITE_CHECK_HEADLESS=false` shows the window.
The demo website has a **My applications** page for this (step 7 of the demo script).

### Skill graph setup (C4, Neo4j)

Optional — without it the same graph runs in memory.

1. Install **Neo4j Desktop** (https://neo4j.com/download/), create a local database (Neo4j 5) and start it.
2. In `.env` set `NEO4J_URI=neo4j://localhost:7687`, `NEO4J_USER=neo4j` and `NEO4J_PASSWORD=...`
3. `pip install -r requirements.txt` (installs the `neo4j` driver), then load the graph:
   `python -m scripts.setup_neo4j`
4. Restart the backend. `GET /api/health` shows `"graph": "neo4j"`; `GET /api/graph/stats` shows its size.

The graph holds `(:Skill)-[:RELATED_TO]->(:Skill)` and `(:JobTitle)-[:REQUIRES]->(:Skill)` from the seed data, and every
job posting you add as `(:Posting)-[:NEEDS]->(:Skill)`. From the postings it learns:

- **Skills asked together** — when 2 or more postings ask for both a skill you are missing and one you have, the match
  shows it as a related skill ("asked together in 3 job postings"), and the resume writer may highlight it.
  The same job saved more than once (read again, or once from its link and once as text) counts as **one** posting.
- **New job titles** — a title that is not in the seed data gets the skills its postings ask for most.

If Neo4j stops answering while the app runs, each question falls back to the in-memory graph, so matching and
tailoring keep working. An empty Neo4j database is loaded with the seed data automatically on first connect.

### Follow-up reminders (C7 + C2)

When an application is still **Applied** and the company has not replied for `FOLLOW_UP_AFTER_DAYS` (default 7),
the Tracker shows **"N applications need a follow-up"** and a **Follow up** badge on the job. On the job's page, the
**Follow-up** card writes a short, polite follow-up email with the free AI model (same honesty checks as the cover
letter). Irish never sends it: open it in your email app, send it, then press **I sent it** - the reminder restarts and
comes back once more if there is still no reply (at most `FOLLOW_UP_MAX`, default 2). An automatic "we received your
application" email does not count as a reply; any other job email from the company does. You can also stop reminders
for one job.

### Cover letters (C2)

On the Tailor screen, the **Cover letter** card (between steps 4 and 5) writes a one-page letter for the job with the
same free AI model as the tailored resume. Pick a tone (Professional / Enthusiastic / Short), add instructions,
edit it, and save it as PDF / DOCX / TXT into `history/<company>/`. It is saved with the application, so it comes back
when you continue the application later.

Honesty: the letter is written from the **original** resume (not the AI-tailored one), and after writing it is checked
for skills the job wants that are not on the resume, and for numbers / percentages that are in neither the resume nor
the posting. Anything found is shown as **"Check before sending"** so it can be fixed before the letter is sent.
Without a reachable AI model, an offline template letter is used.

### Semantic match (embeddings + pgvector)

Compares resumes and postings by **meaning**, not exact words ("ML engineer" matches "machine learning"):

- **Overall fit** — `POST /match` now also returns `fit` (0–100) next to the skill score
- **Best resume for this job** — `GET /postings/{id}/best-resumes`
- **Duplicate posting / already applied** — `GET /postings/{id}/duplicates`
- **Similar past applications and their outcome** — `GET /tracker/jobs/{id}/similar`

The model (`BAAI/bge-small-en-v1.5`, ~130 MB) downloads once into `data/embedding_model/` and then runs offline. It loads
in the background when the backend starts, so no request waits for it. If it cannot be downloaded (no internet, a
blocked network), the app carries on without the meaning-based extras and Settings shows why; it tries again after
10 minutes. The "already applied" warning still works then, by matching the link or the company and job title.
With PostgreSQL + the pgvector extension, vectors are stored in a `vector` column with an HNSW index;
otherwise they are kept in the normal store and searched in the app. Set `EMBEDDINGS_ENABLED=false` to turn it off.

pgvector on Windows: build it with Visual Studio C++ tools (`nmake /F Makefile.win`, see https://github.com/pgvector/pgvector#windows)
and copy `vector.dll`, `vector.control` and `sqlector--*.sql` into the PostgreSQL folder.

### Google Cloud copy of saved resumes (optional)

Every resume and cover letter saved into `history/<company>/` can also be copied to Google Cloud Storage:

1. `pip install google-cloud-storage`
2. Create a bucket, then in `.env` set `GCS_BUCKET=your-bucket` and either `GCS_CREDENTIALS_FILE=` (a service-account
   key `.json` kept **outside** this repository) or sign in once with `gcloud auth application-default login`.

Files go to `gs://<bucket>/resumes/<company>/<file>`; the save response shows the `cloud` address. Deleting from history
(`DELETE /history?target=all` or a file name) also deletes the cloud copy. The local file is always kept: a cloud error
is shown as `cloud_error` and never stops the save.

### Apply agent (C9)

Tailor step 5 **"Open job portal to apply"** opens the job site in a browser window on this computer and fills the
application for you:

1. **Starts the application.** Clicks Apply (on Workday: *Autofill with Resume*, so Workday reads the tailored resume).
2. **Signs in** with a saved login from **Logins**, only if you gave that site permission. Without one, or when the
   site asks for a code, a CAPTCHA or a new account, it waits for you to do it in the browser window ("I did it, continue").
   It never creates an account or solves a CAPTCHA by itself.
3. **Fills one section at a time** from the Profile (name, email, phone, address, city, province, postal code, links,
   school), your **Saved answers**, and the tailored resume (uploaded as `<Your_Name>_Resume.pdf`, also saved in
   `history/<company>/`). Long written questions ("Why do you want to work here?") are written by the free AI model
   from your resume and shown in **yellow** so you check them; with the offline model you are asked instead.
4. **Asks you** for anything it does not know. Personal questions (gender, disability, veteran …), legal questions
   (work authorization, sponsorship …) and every "I agree" box are **never guessed**. Tick *Save this answer for next
   time* and it is not asked again (see Profile → Saved answers). "I agree" answers and ID / bank numbers are never saved.
5. **"Is all this correct? Go further?"** after each section: change any value, then continue — or stop and finish
   by hand. The browser window stays open.
6. **"Submit this application?"** on the last page, with a summary. Only after **Submit application** does it press
   the site's Submit button. When the site confirms, the job moves to the Job Tracker by itself, with a note of what
   was sent (personal answers hidden).

Setup (once): `pip install playwright`. It uses Google Chrome, or Microsoft Edge, if one is installed; otherwise also
run `python -m playwright install chromium`. The agent has its own browser profile in `data/browser_profile/`
(git-ignored), so job-site sign-ins are remembered. Settings in `.env`: `APPLY_BROWSER_CHANNEL` (auto / chrome / msedge /
chromium), `APPLY_BROWSER_HEADLESS`, `APPLY_WAIT_MINUTES`.

Works best on Workday, Greenhouse and Lever forms, and reads most other forms. Not done by the agent yet: adding extra
work-experience or education entries with an "Add" button (Workday fills these from the resume), and uploading files
other than the resume and cover letter — the review tells you to do these in the browser window.
"Apply by hand instead" keeps the old way: open the link, apply yourself, then **Mark as submitted**.

### OCR setup (C3)

Tesseract lives **inside the project** in `tools/tesseract/` (git-ignored, ~130 MB), so nothing is installed on the
C: drive. `configuration/settings.py` finds `tools/tesseract/tesseract.exe` by itself.

```powershell
python -m scripts.setup_tesseract
```

The script uses, in this order: `tools/_downloads/tesseract-5.4.0-win64-portable.zip` (copy it from a team member),
the official UB-Mannheim installer unpacked with 7-Zip, or the same installer run silently into `tools/tesseract`.
To use a Tesseract installed somewhere else, set `TESSERACT_CMD` in `.env`. `GET /api/health` shows
`"ocr": "tesseract 5.4.0... (tools/tesseract)"`.

What C3 reads:

- **Job posting screenshot or photo** — Tailor step 2 → Screenshot (`POST /postings/image`). The menu bar of the job
  site is skipped and the company is read from its own line under the title. Try
  `data/postings/sample_posting_screenshot.png` (demo step 3).
- **Resume photo or scanned PDF** — the resume picker accepts PNG / JPG / WEBP, and a PDF without a text layer is
  read page by page with OCR (`POST /resumes/upload`).

OCR runs once with layout mode 6 (one block of text) and again with mode 3 (automatic layout) only when little was
read; words with very low confidence (borders, icons) are dropped. `OCR_LANGUAGES=eng` (add e.g. `+fra` if that
`.traineddata` file is in `tools/tesseract/tessdata`).

### Demo test website (C8 + C9)

The backend serves a made-up company site for demo step 7 — **Maple Software Careers** (not a real company; nothing
leaves the laptop):

- Posting: `http://127.0.0.1:8000/demo-site/` (paste it in Tailor step 2 → Link; it is read from the file, while
  every other local address is still refused)
- Test login: **demo@maplesoftware.test** / **IrishDemo-2026**

In **Logins**, add company `Maple Software`, site `http://127.0.0.1:8000/demo-site/`, the test login and tick
*permission to apply*. On the Tailor screen, step 5 → pick the **Maple Software** login chip → **Open job portal to apply**: the agent
opens the site, signs in
with the saved login, fills both form pages, asks before it submits, and the job appears in the Tracker.

### Check everything before the demo

With the backend running, in a second terminal:

```powershell
python -m scripts.demo_check
```

It goes through the demo once through the API — screenshot (C3), link (C1), match and graph (C1 + C4), tailored resume
(C2), save to history, tracker email (C7) — prints **OK / WARN / FAIL** for each step and deletes what it created.
WARN means a fallback is in use (for example the in-memory graph because Neo4j is not started, or the offline template
because Ollama is not running).

## Run the frontend

```powershell
cd frontend
npm install
npx expo start        # w = web, a = Android, scan the QR code with Expo Go on a phone
```

For phones, start the backend with `uvicorn backend.main:app --host 0.0.0.0 --port 8000`.
Details: [frontend/README.md](frontend/README.md).

## Main API endpoints (prefix `/api`)

| Flow step | Method & path |
|---|---|
| Upload resume / reuse the resume of a submitted application | `POST /resumes/upload`, `POST /resumes/from-tailored` |
| Applications in progress (Tailor tab → Application progress) | `GET/POST /applications`, `GET/PATCH/DELETE /applications/{id}` |
| "Choose a resume" popup (submitted, recent uploads, profile) | `GET /applications/resume-options` |
| Job posting from link / text / screenshot | `POST /postings/link`, `/postings/text`, `/postings/image` |
| Matching & missing skills + graph context | `POST /match` |
| Write tailored resume | `POST /tailor` → `PUT /tailored/{id}` to edit |
| Follow-up reminders + email | `GET /tracker/follow-ups`, `POST /tracker/jobs/{id}/follow-up/draft`, `.../follow-up/sent`, `.../follow-up/mute` |
| Write / edit / save a cover letter | `POST /cover-letters`, `PUT /cover-letters/{id}`, `POST /cover-letters/{id}/save` |
| Save as DOCX/PDF/TXT into `history/<company>/` | `POST /tailored/{id}/save`, `GET /history`, `DELETE /history?target=all` |
| Open job portal → "Waiting to submit" → Mark as submitted → tracker | `POST /applications/{id}/open-portal`, `POST /applications/{id}/submit` |
| Apply agent: start, follow, answer, check a section, submit | `POST /applications/{id}/apply-agent`, `GET /apply-agent/{session}`, `POST /apply-agent/{session}/answers`, `.../review`, `.../submit`, `.../continue`, `.../stop`, `.../close`, `GET /apply-agent/status` |
| Saved answers (reused by the apply agent) | `GET /apply-answers`, `PUT/DELETE /apply-answers/{id}` |
| Tracker list, filters, details, status | `GET /tracker/jobs`, `GET/PATCH /tracker/jobs/{id}` |
| Test email / mailbox check | `POST /tracker/emails`, `POST /tracker/check-mailbox` |
| Read the status on the company's job site | `POST /tracker/jobs/{id}/check-site` |
| After "Successful" | `POST /tracker/success-action` (delete_history / save_zip / stop_tracker), `GET /tracker/export` |
| Credential manager | `GET/POST /credentials`, `PATCH/DELETE /credentials/{id}` |
| Profile form | `GET/PUT /profile`, `GET /profile/resume-preview` |
| Skill graph | `GET /graph/related/{skill}`, `/graph/subgraph`, `/graph/title` |
| Health | `GET /health` |

## Configuration scripts

```powershell
python -m configuration.local_save "Company" "my_resume" pdf data\resumes\sample_resume.txt
python -m configuration.local_delete all                 # or a file name
python -m configuration.google_cloud_upload history\Company\my_resume.pdf
python -m configuration.google_cloud_delete all
python -m scripts.export_neo4j_seed                      # writes database/neo4j_seed.cypher
python -m scripts.setup_postgres --migrate               # PostgreSQL database + tables + copy JSON data
python -m scripts.setup_tesseract                        # Tesseract OCR into tools/tesseract (C3)
python -m scripts.demo_check                             # check every component before the demo
python -m scripts.load_sample_data --emails              # load + check all sample resumes, postings, test emails (B3)
python -m scripts.setup_gmail                            # sign in to Gmail once, read-only (C7)
python -m scripts.make_demo_screenshot                   # redraw data/postings/sample_posting_screenshot.png
```

## Tests

```powershell
python -m pytest testing/unit_tests -q
```

158 tests (latest run: [testing/text/test_results_2026-12-07.md](testing/text/test_results_2026-12-07.md)).
Tests use a temporary data folder and the offline `stub` LLM, so they never touch your real data or need a model.
The apply agent tests run a real, invisible browser against a fake Workday-style site in
`testing/unit_tests/fake_portal/` (skipped when no browser is installed).
To also test the PostgreSQL store, set `$env:TEST_DATABASE_URL = "postgresql://postgres:PASSWORD@localhost:5432/irish_test"` (a throwaway database).

**Browser test of the whole demo** (proposal B10: "all demo steps pass twice in a row"). With the web app running
(`python -m start.web`):

```powershell
python -m testing.e2e.run_browser_demo --shots testing/photo/<date>
```

It starts its own backend on port 8010 with an empty temporary data folder (your tracker, logins and history are never
touched), clicks through Logins, Profile, Tailor, the apply agent, the Tracker, the job site check, a screenshot posting,
Settings and the phone layout, and prints PASS / FAIL for each of the 25 checks, two rounds in a row.

## Folder structure

```
Irish/
  README.md
  assets/            logo
  docs/              proposal/  report/  presentation/
  configuration/     settings, local_save, local_delete, google_cloud_upload, google_cloud_delete
  frontend/          Expo app: src/ (routes, screens, services), common-components/,
                     platforms/web | android | ios (platform-only files and overrides)
  backend/           main.py, api/, text_recognition/ (C1), text_generation/ (C2),
                     image_recognition/ (C3), graph_rag/ (C4), storage/ (C5),
                     job_tracker/ (C7), credential_manager/ (C8), apply_agent/ (C9), profile/,
                     demo_site/ (test website for the demo)
  testing/           photo/  video/  text/  unit_tests/  e2e/ (browser test of the demo)
  history/           saved resumes (local only, git-ignored)
  database/          postgres_schema.sql (C5) and neo4j_seed.cypher (C4)
  scripts/           utilities (setup_tesseract, demo_check, setup_neo4j, setup_postgres ...)
  data/              sample data (B3): 5 resumes, 10 job postings + a posting screenshot,
                     12 test emails (emails/test_emails.json, English and French)
  tools/             portable Tesseract OCR (git-ignored, python -m scripts.setup_tesseract)
```

## Security notes

- `.env`, the credential key and `data/irish_store.json` are git-ignored (risks R5, R11).
- Passwords are encrypted and never returned by the API.
- The app never opens a site or applies without the user's permission for that site.
- The apply agent never presses Submit, accepts terms or creates an account without the user; passwords are never
  sent to the AI model and never shown in the app.
- The mailbox is opened read-only (Gmail API scope `gmail.readonly`, or IMAP read-only); only subject, sender, time
  and link are saved (R9).
- The job site check only reads, and only on sites you gave permission for. Emails with no job words are
  never sent to an AI model; `EMAIL_CLASSIFIER=rules` keeps every email on the laptop.
- Job links to private/local network addresses are refused.

> Local setup: backend (uvicorn) and frontend (Expo web / Expo Go) run instructions were tested on Windows.
