# Merge overlap report (1 Dec 2026)

**Prepared by:** Kavya Vasani
**For:** Harpreet, Vasu, Chaitanya, Dhruv
**Code checked:** `origin/vasupatel` at `86363a4`, which already includes `harpreet`, `chaitanya` and `kavyavasani`

## Summary

- Every teammate branch (`vasupatel`, `harpreet`, `chaitanya`, `kavyavasani`, `dhruv`, `main`) is fully included in `vasupatel`. No commits are missing.
- 18 files were changed by more than one person. In almost all of them the work was combined correctly, and nobody's feature was lost.
- Unit tests: **58 passed, 5 skipped**. The skipped tests need `TEST_DATABASE_URL`, a PostgreSQL test database. The backend starts, and `npx tsc --noEmit` on the frontend is clean.
- **One real gap needs a fix.** Harpreet's apply fixes (`ba9f69e`, `e4e2d61`) are in the `/apply` route, but the frontend no longer calls that route. Details are in section 3.

## 1. How this was checked

1. `git merge-base --is-ancestor` was run for every branch tip against the merged code.
2. For every commit since the last shared point (`65867d4`), each added line longer than 20 characters was searched for in the final file.
3. Every missing line was looked at by hand, to decide whether it was **reworked** (the feature is still there in another form) or **lost** (the behaviour is gone).

| Commit | Author | What it did | Lines still present |
|---|---|---|---|
| 9c868dd | Kavya | Company name detection fix | 226 / 230 |
| e0de2dc | Chaitanya | PostgreSQL data store (C5) | 316 / 318 |
| 34fb289 | Vasu | Application progress tab and resume picker | 1235 / 1250 |
| 1f55cbe | Chaitanya | Semantic match | 595 / 618 |
| 8150041 | Chaitanya | Cover letter generator | 579 / 581 |
| 5a1214c | Chaitanya | Follow-up reminders | 520 / 522 |
| eb227d5 | Harpreet | Skill extraction fixes | 46 / 47 |
| ba9f69e | Harpreet | Apply: no duplicates, login must match, link fallback | 26 / 27 (but see section 3) |
| e4e2d61 | Harpreet | Save toast, report duplicate applications | 3 / 8 |
| 8aa0180 | Harpreet | Download the selected format | 6 / 7 |
| all other commits | | | 100% |

## 2. Files changed by more than one person

| File | Changed by | Result |
|---|---|---|
| `frontend/src/screens/dependent/TailorScreen.tsx` | Vasu, Chaitanya ×2, Harpreet ×2 | Combined. Vasu rewrote the screen around saved applications. Chaitanya's best resume and duplicate warning moved into it (`DuplicateWarning`, `BetterResume`, `extras.best` / `extras.dup`). Harpreet's save toast and download fix are kept. Harpreet's "already in the tracker" toast for Apply is gone (section 3). |
| `frontend/src/services/dependent/api.ts` | Vasu, Chaitanya ×3, Harpreet | Combined. All the API calls are there. `api.apply()` still exists but nothing uses it now. |
| `frontend/src/services/independent/types.ts` | Vasu, Chaitanya ×3 | Combined. Chaitanya's `cover_letter_id` was added to the application fields. |
| `frontend/src/screens/dependent/TrackerScreen.tsx` | Chaitanya, Harpreet | Combined: follow-up badge, plus no "Unknown company". |
| `frontend/common-components/independent/Segmented.tsx` | Vasu, Harpreet | Combined: accessible labels kept. |
| `backend/main.py` | Vasu, Chaitanya ×3 | Combined. All routers are registered (system, resume, semantic, cover letter, application, tracker, follow-up, credentials, profile, graph). |
| `backend/api/dependent/resume_routes.py` | Vasu, Chaitanya, Harpreet ×2 | Combined. Resume upload now also builds the embedding (Chaitanya) and records the source (Vasu). `/apply` keeps all of Harpreet's checks. |
| `backend/api/independent/schemas.py` | Vasu, Chaitanya ×2 | Combined. |
| `backend/applications/dependent/application_service.py` | Vasu, Chaitanya | Combined (cover letter saved with the application). Missing Harpreet's apply checks (section 3). |
| `backend/applications/independent/application_rules.py` | Vasu, Chaitanya | Combined. `cover_letter_id` is editable and is reset when the resume or posting changes. |
| `backend/storage/dependent/store.py` | Vasu, Chaitanya ×2 | Combined: PostgreSQL store, plus the JSON file as fallback. |
| `backend/job_tracker/dependent/tracker_service.py` | Chaitanya ×2, Harpreet | Combined: follow-ups, plus `find_job_for_posting`. |
| `backend/text_recognition/independent/skill_extractor.py` | Kavya, Harpreet ×2 | Combined. Kavya's company detection is kept as written. Harpreet's `clip_text` replaced the old `lines[0][:120]`, which is intended. |
| `README.md`, `.gitignore` | Vasu, Chaitanya, Harpreet | Combined. Only status-table rows were updated. |
| `testing/unit_tests/test_applications.py`, `test_followup.py`, `test_semantic.py` | Vasu, Chaitanya | Combined. Vasu's `86363a4` changed these tests to use separate jobs, because duplicates are now skipped. |

## 3. Gap to fix: apply checks are not in the new Tailor flow

**Background.** Harpreet's `ba9f69e` and `e4e2d61` added three fixes to `POST /apply` in `backend/api/dependent/resume_routes.py`:

1. **No duplicate jobs.** `find_job_for_posting()` returns the existing tracker job, and the response says `already_applied: true`.
2. **Login must match the posting.** A saved login for company A cannot be used on company B's posting.
3. **Link fallback.** If the posting has no link, the company's site from the saved login is opened instead.

The frontend then showed the toast "Already in the tracker for this posting".

**What changed.** Vasu's `34fb289` replaced the Apply button with two steps, **Open portal** and **Mark as submitted**. These call:

- `open_portal()` in `backend/applications/dependent/application_service.py`. It checks `permission_to_apply` but not that the login matches the posting, and it opens only `app["url"]`, with no fallback.
- `submit_application()` in the same file. It calls `add_job(...)` directly, without `find_job_for_posting()`.

`TailorScreen.tsx` no longer calls `api.apply()`, so none of the three fixes is active in the app today. The tests still pass because they call `/apply` directly.

**What a user would see:**
- Submitting two applications for the same posting creates **two tracker rows**. The Tailor screen does warn first ("You may have applied to this job already").
- A login saved for another company can be used without any error.
- A posting with no link opens nothing.

**Suggested fix (small):**
- In `submit_application()`, call `find_job_for_posting(posting_id, url, company, title)` before `add_job()`. If a job is found, link to it instead of adding a new one, and return `already_applied`.
- In `open_portal()`, reuse `_login_matches_posting()` and the `site_url` fallback from `resume_routes.py`. Moving them into `application_rules.py` would let both routes share them.
- In `TailorScreen.tsx`, show the "Already in the tracker for this posting" toast after **Mark as submitted**.
- Add a test that submits two applications for the same posting and expects one tracker job.

Harpreet, these were your fixes, so could you take this one, or tell Vasu?

## 4. Smaller notes (no action needed)

- `api.apply()` in `frontend/src/services/dependent/api.ts` and `POST /apply` are no longer used by the app. Keep them for the tests, or remove them after the fix above.
- The PostgreSQL tests are skipped unless `TEST_DATABASE_URL` is set. Run them once against a real database before the demo.
- New Python packages: `psycopg[binary,pool]` and `fastembed`. Run `pip install -r requirements.txt` after pulling. `fastembed` downloads a model of about 130 MB on first use.
