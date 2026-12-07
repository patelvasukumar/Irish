# Test cases and results: Part 2 "Component adding" (C6 User interface), 2026-12-07

**Owner of part 2 (proposal, Work plan):** Chaitanya Patel
**Scope:** "The screens and common components: user interface, job tracker panel, credential manager and profile form."
**Code tested:** `chaitanya` with `vasupatel` merged in (Vasu's commits of 4-7 Dec 2026), on Windows 11.

## Summary

| Check | Result |
| --- | --- |
| Frontend unit tests (`cd frontend && npm test`) | **38 passed**, 0 failed |
| Frontend type check and lint (`npx tsc --noEmit`, `npx eslint .`) | 0 errors, 0 warnings |
| Backend tests with PostgreSQL turned on (`TEST_DATABASE_URL` set) | **159 passed**, 4 skipped (C3 OCR: Tesseract not set up on this laptop) |
| Whole backend suite running on PostgreSQL (C5) instead of the JSON file | **154 passed**, 9 skipped |
| Live check of the part 2 screens' features against the running backend | **17 / 17** (script in section 3) |
| One code base: bundles for web, Android and iOS (Expo dev server) | **3 / 3 built**, 0 errors; each holds only its own platform override |
| Browser test of the demo (`python -m testing.e2e.run_browser_demo`), 2 rounds | **24 / 25 each round.** Every part 2 check passed twice; the 1 failure is C3 (see section 5) |
| iPhone (Expo Go) | 10 screenshots: [testing/photo/ios/](../photo/ios/) |

## 1. Test cases

Proposal references: TD = Topic description, F = Application flow, FS = Folder structure, S = In-scope table,
C6 = component table, D6 / D7 = demonstration steps 6 / 7, R = risks.

### One code base and common components

| ID | Requirement (proposal) | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| UI-01 | One code base for web, Android and iOS (TD, S) | Bundle the app for `platform=web`, `android`, `ios` | All three build with no errors | **Pass** |
| UI-02 | Screens call common components (TD, FS) | Screens import UI parts only from `@common/dependent` | Same components on every screen | **Pass** |
| UI-03 | A platform can override a common component (TD) | Search each bundle for the overrides | Web: `WebTextField`; Android: `AndroidButton`; iOS: `IOSTextField`; each only in its own bundle | **Pass** |
| UI-04 | `dependent` / `independent` folders; independent files can be tested on their own (FS) | `npm test` | Helpers and components tested alone | **Pass** (38 tests) |
| UI-05 | Fits a phone screen (S, R4) | Browser test at 390 × 844 on the 5 tabs; Expo Go on an iPhone | No sideways scrolling; screens usable on the iPhone | **Pass** |
| UI-06 | Errors are announced to screen readers (common component Banner) | Render a danger Banner | Read as one "alert" element | **Pass** |

### Job Application Tracker panel (D6)

| ID | Requirement (proposal) | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| TR-01 | The tracker opens from the app | Tap the **Tracker** tab | Tracker panel opens | **Pass** (the tab is the button) |
| TR-02 | Newest job on top (TD) | Add two jobs | The newer one is first | **Pass** |
| TR-03 | Four statuses (TD) | Open a job | Applied, Interview in progress, Rejected, Successful | **Pass** |
| TR-04 | Filter by time, company, city and province (TD) | Use each filter | Only matching jobs | **Pass** |
| TR-05 | Filters show only places in the list (TD) | Add jobs in Kingston, Windsor | Only those cities are offered, no others | **Pass** |
| TR-06 | Each place shown once | Add jobs with province "ON" and "Ontario" | One "Ontario" filter | **Pass** (bug fixed, see section 2) |
| TR-07 | Write notes (TD, F) | Write and save a note | Note kept | **Pass** |
| TR-08 | See which resume was used (TD) | **Resume used** on the job | The tailored resume opens | **Pass** |
| TR-09 | Emails in time order (TD, F) | Send a test email for the job | Email shown on the job, oldest first, with "Open email" | **Pass** |
| TR-10 | Change the status by hand (TD, F) | Tap a status chip | Status and history updated | **Pass** |
| TR-11 | Successful: delete history, save ZIP, or stop (TD, F) | Set **Successful** | The three options | **Pass** |
| TR-12 | R10: confirm before deleting, suggest the ZIP first | Delete without confirming | Refused: "Tip: save a ZIP archive first" | **Pass** |
| TR-13 | R8: fix an email linked to the wrong job | **Wrong job?** on an email | Email moved to the chosen job | **Pass** |
| TR-14 | Status summary (added 3 Dec) | Tap the *Rejected* tile | Only rejected jobs; counts stay for all jobs | **Pass** |

### Credential manager (D7)

| ID | Requirement (proposal) | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| CR-01 | **Add company credential** button (TD) | Logins tab | Button with this label | **Pass** |
| CR-02 | One screen shows the logins for all websites (TD) | Save a login | Listed on the Logins screen | **Pass** |
| CR-03 | Change or delete a login (TD) | Edit, then delete | Changes kept; deleted after confirming | **Pass** |
| CR-04 | Permission per website to open, sign in and apply (TD) | Switch on permission | Saved per login | **Pass** |
| CR-05 | R11: logins encrypted on the laptop, never shown | Read the logins from the API | Password never returned (`********`) | **Pass** |
| CR-06 | With permission, the app opens the site and signs in (D7) | Demo website, saved login, **Open job portal to apply** | Signs in by itself, asks before Submit | **Pass** (browser test, 2 rounds) |

### Profile form (D7)

| ID | Requirement (proposal) | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| PR-01 | Name, contact, education, work experience, skills (TD) | Fill in and save | All kept | **Pass** |
| PR-02 | Used to write a resume when there is none (TD, F) | **Preview resume** | Resume with the name, school, job and skills | **Pass** |
| PR-03 | Completeness meter (added 3 Dec) | Empty profile, then fill in | 0 % → 100 %; tapping a hint scrolls to its section | **Pass** |

## 2. Problems found and fixed in part 2

| # | Where | Problem | Fix | Test |
| --- | --- | --- | --- | --- |
| 1 | Tracker filters | A job saved with province "ON" showed a separate "ON" filter next to "Ontario" (bug 12 was fixed only for the profile form) | Jobs store the full province name; filters treat short/full names and letter case as the same (`f2b7e11`) | `test_tracker_filters.py` (fails on the old code) |
| 2 | Common component Banner | The error banner was not one screen-reader element, so VoiceOver/TalkBack did not announce errors | One element, role "alert", announced at once on Android (`776b487`) | `commonComponents.test.tsx` |
| 3 | Frontend | No frontend tests at all, although the proposal says independent files can be tested on their own | Jest (jest-expo) + React Native Testing Library, `npm test` (`5c2fd34`) | 38 tests |

## 3. How to repeat

```powershell
cd frontend; npm test; npx tsc --noEmit; npx eslint .             # frontend
cd ..; python -m pytest testing/unit_tests -q                      # backend
python -m start.web                                                # then, in another terminal:
python -m testing.e2e.run_browser_demo                             # demo steps in a browser, 2 rounds
```

The live check of the part 2 features calls the running backend the way the screens do (add jobs, filter, note,
test email, Successful, ZIP, save / edit / delete a login, save the profile, preview the resume), then deletes its
own test data and restores the profile.

## 4. Demonstration steps 6 and 7 (browser test, 2 rounds)

| Check | Round 1 | Round 2 |
| --- | --- | --- |
| C8 Logins: login saved with permission | Pass | Pass |
| C8 Logins: the password is never sent back | Pass | Pass |
| Profile form saves | Pass | Pass |
| C9 apply agent: "is this correct?", asks before Submit, submitted | Pass | Pass |
| Submitted job is in the Tracker | Pass | Pass |
| C7 test email moves the job to Interview | Pass | Pass |
| Tracker filter by city | Pass | Pass |
| Tracker notes saved | Pass | Pass |
| C7 + C8 job site check signs in and reads the status | Pass | Pass |
| Successful shows the delete / ZIP / stop options | Pass | Pass |
| Tracker history saved as a ZIP archive | Pass | Pass |
| Phone size: Tailor, Tracker, Logins, Profile, History fit the screen | Pass | Pass |

## 5. Still open

| Item | Note |
| --- | --- |
| Android phone | The Android bundle builds; no screenshots from a real Android phone yet |
| C3 screenshot step (not part 2) | Failed in the browser test on this laptop only because Tesseract is not set up here: run `python -m scripts.setup_tesseract` before the demo |
