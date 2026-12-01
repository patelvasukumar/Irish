# Bug report (1 Dec 2026): "Open job portal to apply" does not apply automatically

**Reported by:** Kavya Vasani
**Status:** known, the team is working on it. Recorded here so the fix can be tracked and retested.
**Code tested:** `origin/vasupatel` at `86363a4` on Windows
**Priority:** high. Automatic applying is a core feature of Irish (C8, credential manager and auto-apply).

## Steps to reproduce

1. On the **Logins** tab, save a login for a company and turn on **permission to apply**.
2. On the Tailor screen, go through steps 1 to 4 for a posting from that company.
3. At step 5, choose the saved login and click **Open job portal to apply**.

**Expected:** Irish signs in to the job site with the saved login and fills in and submits the application with the tailored resume. Then it asks the user to confirm, or marks the application as submitted.
**Actual:** Irish only opens the posting link in the browser. The card changes to "Waiting to submit", and the user has to sign in, fill in the form and submit everything by hand, then click **Mark as submitted**.

## What the code does now

- `open_portal()` in `backend/applications/dependent/application_service.py` checks `permission_to_apply` and then returns `open_url` plus `automation: "permitted - open the site to finish applying"`. The comment says *"Browser automation (sign in + apply) is a later step"*.
- `POST /api/apply` in `backend/api/dependent/resume_routes.py` has the same comment and behaviour.
- `get_login_for_automation()` in `backend/credential_manager/dependent/credential_service.py` exists, and refuses unless permission is given. **Nothing calls it yet.**
- `requirements.txt` has no browser automation library yet (for example Playwright).
- `TailorScreen.tsx` (step 5) only calls `api.openPortal()` and opens the link.

## Notes for whoever builds it

- Fix the open apply-check bugs first (see `testing/bug_verification_2026-12-01.md`). The saved login is still not checked against the posting's company (#2), and there is no link fallback (#11), in the current Open portal flow. Auto-apply must never sign in to company B with company A's login.
- Use `get_login_for_automation()`, so the permission check stays in one place.
- Keep the user in control: show what will be submitted and ask for a final confirmation before clicking the site's Submit button.
- Many job sites have CAPTCHAs, two-step sign-in or long custom forms. If Irish can't finish, it should stop, open the page for the user to finish, and keep "Waiting to submit".
- Never write passwords to logs or to the JSON or PostgreSQL store in plain text.

## How I'll retest

1. With a saved, permitted login that matches the posting: the application is filled in and submitted after my confirmation, and the job appears in the Tracker once.
2. With a login from another company: it is refused.
3. Without permission to apply: nothing is opened automatically.
4. On a site with a CAPTCHA: Irish stops and hands over to me.
