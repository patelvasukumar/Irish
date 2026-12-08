# Irish — demo script (10 minutes)

Follows section 5a of the final proposal. Every step below works on the web app at
`http://localhost:8081` with the backend at `http://127.0.0.1:8000`.

## Before the demo (5 minutes)

1. Start Neo4j Desktop (database running), then Ollama (or set `LLM_PROVIDER` in `.env`).
   After pulling new code: `pip install -r requirements.txt` in the `.venv`.
2. Terminal 1: `python -m start.backend` — Terminal 2: `python -m start.web`
3. Terminal 3: `python -m scripts.demo_check` — every line should be **OK**
   (WARN = a fallback is used: in-memory graph, or the offline template instead of the AI model).
   The day before: `python -m testing.e2e.run_browser_demo` clicks through every step below in a browser, twice
   (it uses its own empty data, so your demo data stays as it is).
4. **Settings** (sidebar, or the gear icon on a phone) → *Connection successful*, then the *AI model configuration*
   and *System components* cards: C2 model, C3 `tesseract 5.4.0 (tools/tesseract)`, C4 `neo4j`.
5. Have ready: `data/resumes/sample_resume.txt`, `data/postings/sample_posting_screenshot.png`,
   the link `http://127.0.0.1:8000/demo-site/` and the test login below.

| Test website | Value |
| --- | --- |
| Company | Maple Software (made up — not a real company) |
| Site / posting link | `http://127.0.0.1:8000/demo-site/` |
| Login | `demo@maplesoftware.test` |
| Password | `IrishDemo-2026` |

## Script

| Step | Presenter | What to do | What the audience sees | Component |
| --- | --- | --- | --- | --- |
| 1 | Vasu Patel | Slides: the problem and the system diagram (Figure 1 of the proposal) | Why one resume does not fit every job | — |
| 2 | Vasu Patel | Tailor tab → step 1 *Choose a resume* → upload `sample_resume.txt`. Step 2 → **Link** → paste `http://127.0.0.1:8000/demo-site/` → Read | Title *Junior Full Stack Developer*, company *Maple Software*, Ottawa, and the skills found | C1 |
| 3 | Kavya Vasani | Step 2 → **Screenshot** → choose `sample_posting_screenshot.png` | *Junior Data Analyst* at *Northern Lights Analytics*, Toronto, skills (SQL, Python, Pandas…) and "Read from screenshot (OCR confidence 9x%)" | C3 |
| 4 | Kavya Vasani | Go back to the Maple Software posting. Step 3 shows the match | Matching and missing skills, score, **Related skills you have (Graph RAG)**, "Graph: neo4j" | C1 + C4 |
| 5 | Chaitanya Patel | Step 4 → **Write tailored resume** (provider *Default*). Fix any "Check before sending" line, **Save changes**, save as **PDF**; History tab | The tailored resume, the honesty check, the file in `history/Maple_Software/` | C2 |
| 6 | Chaitanya Patel | Step 5 → **Mark as submitted** (or let step 7 do it). Tracker tab: the job is on top → **Test email** → choose the interview sample → Send. Filter by city *Ottawa*, open the job, write a note, open the email, set status **Successful** | Status changes to *Interview in progress* (toast says who sorted it: rules or AI), then the delete / ZIP / stop options | C7 (+ C2) |
| 7 | Harpreet Singh | **My Profile**: show the form. **Company Logins** → **Add company credential** → *Maple Software*, `http://127.0.0.1:8000/demo-site/`, the test login, turn on **Application permission** → **Save credential**. Tailor → step 5 → pick the **Maple Software** login chip → **Open job portal to apply**. Then Tracker → open the job → **Check job site** | A browser window opens the test site, **signs in by itself**, fills *My Information* and *Application Questions* section by section, asks "Is this correct?", and asks before **Submit**. The job moves to the Tracker. *Check job site* signs in again, opens **My applications** and reads "Interview scheduled" → status *Interview in progress* ("by the tracker agent (job site)") | C8 (+ C9, C7) |
| 8 | Dhruv Malan | Show `configuration/settings.py` / `.env`: change `LLM_PROVIDER` (e.g. `ollama` → `groq` or `claude`), restart the backend, **Settings** shows the new model. Results and wrap-up | One place to change the AI model | — |

## If something fails on the day (risk R3)

- No AI model reachable → the app uses the offline template (the toast says so); keep going.
- Neo4j not started → the in-memory graph gives the same related skills ("Graph: in-memory").
- The browser window does not open in step 7 → *Apply by hand instead* → open the link, sign in with the test login,
  then **Mark as submitted**. *Check job site* needs the same browser: skip it and show the test email instead.
- Play the backup recording (Dhruv).
