# Bug verification: 24 Nov 2026 bug report (retested 1 Dec 2026)

**Tested by:** Kavya Vasani
**Fixes by:** Harpreet (commits from 29 Nov 2026)
**Code tested:** `origin/vasupatel` at `86363a4`, which includes Harpreet's fixes, Vasu's new Tailor flow and Chaitanya's features
**Original report:** `testing/bug_report_2026-11-24.md`

## How I tested

- Ran Harpreet's regression tests, `testing/unit_tests/test_bug_report_fixes.py`: 16 passed. The full suite gave 58 passed and 5 skipped (the skipped ones need PostgreSQL).
- Retested each bug with my own input, using the same steps as the original report.
- Tested the apply bugs (1, 2, 10, 11) through the flow the app uses now: Tailor, then **Open portal** (`/api/applications/{id}/open-portal`), then **Mark as submitted** (`/api/applications/{id}/submit`). I also tested the old `/api/apply` route.
- Checked the frontend bugs (3, 13, 14) in the screen code.

## Not fixed yet in the app (3 bugs)

Harpreet fixed these in `POST /api/apply`, and his tests for that route pass. But since Vasu's change, the Tailor screen no longer calls `/api/apply`. It uses `open_portal()` and `submit_application()` in `backend/applications/dependent/application_service.py`, which don't have the fixes. See `docs/report/merge_overlap_report_2026-12-01.md`, section 3.

| # | Bug | Result through the app's current flow |
|---|---|---|
| 1 | Apply creates duplicate tracker jobs | **Still open.** Submitting two applications for the same posting gave 2 tracker rows. |
| 2 | Login not checked against the posting's company | **Still open.** Open portal with an "Other Company" login on a Maple Software posting returned 200 "permitted - open the site to finish applying". |
| 11 | No link to open when a login is chosen | **Still open.** Open portal with a login, on a posting with no link, returned `open_url: null`. |

## Verified fixed

### Bug 3: Screens show an error with retry when the backend is down

**Status:** verified fixed. **Fixed by:** Harpreet (15055e1). **Tested by:** Kavya, 1 Dec 2026.

Logins, History and Tracker now show "Could not load ..." with a **Try again** button when loading fails and there is no data. They no longer show "No saved logins" or "No saved resumes". Checked in `CredentialsScreen.tsx`, `HistoryScreen.tsx` and `TrackerScreen.tsx`.

### Bug 4: Title is cut at a whole word

**Status:** verified fixed. **Fixed by:** Harpreet (eb227d5, 60f84b5). **Tested by:** Kavya, 1 Dec 2026.

A first line of 130 characters now becomes a title ending in "...cloud platforms to", cut at a whole word with no half words. History file names use the same clipping (60 characters).

### Bug 5: "Nice to have" skills are not counted as required

**Status:** verified fixed. **Fixed by:** Harpreet (eb227d5). **Tested by:** Kavya, 1 Dec 2026.

Posting with "Requirements: Python, SQL" and "Nice to have: React, TypeScript": required = Python, SQL; optional = React, TypeScript. Optional skills no longer lower the match score.

### Bug 6: Kafka, Spark, Airflow and pytest are detected

**Status:** verified fixed. **Fixed by:** Harpreet (eb227d5, 340b0ad). **Tested by:** Kavya, 1 Dec 2026.

"Kafka, Spark, Airflow and pytest" gives pytest, Kafka, Apache Spark and Airflow.

### Bug 7: A GitHub link no longer counts as the skill Git

**Status:** verified fixed. **Fixed by:** Harpreet (eb227d5). **Tested by:** Kavya, 1 Dec 2026.

`github.com/alex` gives no skills. "Git" is matched only when Git, GitLab or Bitbucket is written.

### Bug 8: Role guess is correct for Data Engineer

**Status:** verified fixed. **Fixed by:** Harpreet (2bda100). **Tested by:** Kavya, 1 Dec 2026.

`skills_for_title("Senior Data Engineer")` returns **Data Engineer**, not Data Analyst.

### Bug 9: Read posting from link works on simple pages

**Status:** verified fixed. **Fixed by:** Harpreet (11000a0). **Tested by:** Kavya, 1 Dec 2026.

`https://example.com/` is read (27 words). Only near-empty pages are rejected now.

### Bug 10: No "Unknown company" placeholder in the tracker

**Status:** verified fixed. **Fixed by:** Harpreet (31e6cd1). **Tested by:** Kavya, 1 Dec 2026.

Submitted a posting with no company through the current flow: the job is saved with company empty, and the Tracker company filter lists only real companies.

### Bug 12: Province is stored as the full name

**Status:** verified fixed. **Fixed by:** Harpreet (f8c1062). **Tested by:** Kavya, 1 Dec 2026.

Typing `ON` in Profile is saved as `Ontario`, so the filters show one value.

### Bug 13: No layout jump after Save on the Tailor tab

**Status:** verified fixed. **Fixed by:** Harpreet (e4e2d61). **Tested by:** Kavya, 1 Dec 2026.

"Saved in history/..." is now a toast, not an inline banner, so the buttons below no longer move.

### Bug 14: Tabs have accessible labels

**Status:** verified fixed. **Fixed by:** Harpreet (b4c154a). **Tested by:** Kavya, 1 Dec 2026.

Bottom tabs have `tabBarAccessibilityLabel`, and segment buttons have `accessibilityRole="tab"` and `accessibilityLabel`.
