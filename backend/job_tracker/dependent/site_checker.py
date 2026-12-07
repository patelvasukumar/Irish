"""
C7 + C8 - The tracker agent checks an application's status on the company's job site.

Flow step 9 of the proposal: besides the emails, the agent looks at the
application page on company websites such as Workday.

  1. Only for a job with a link, and only with a saved login for that site
     that has permission (Logins). Never without the user's permission.
  2. Opens the site in its own browser profile (so it never clashes with an
     apply-agent window), signs in with the saved login, and opens the
     "My Applications" / "Candidate Home" page.
  3. Reads the status in this job's row ("In Review", "Not Selected", "Offer" ...)
     and moves the tracker status forward - the same rule as for emails.

It only reads. It never presses Submit, changes the account or creates one.
A CAPTCHA or a sign-in code stops the check (risk R12): the email agent still
follows the job, and the user can look at the site by hand.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import threading
from datetime import datetime, timezone

from backend.applications.independent.application_rules import login_matches_posting
from backend.apply_agent.dependent.browser import BrowserDriver, BrowserUnavailable
from backend.credential_manager.dependent.credential_service import get_login_for_automation
from backend.job_tracker.dependent.tracker_service import update_job
from backend.job_tracker.independent.email_classifier import should_auto_update
from backend.job_tracker.independent.site_status import ACCOUNT_LINK, candidate_home_url, status_from_page
from backend.storage.dependent.store import CREDENTIALS, JOBS, get_store
from configuration.settings import settings

log = logging.getLogger("irish.site_check")
_one_at_a_time = threading.Lock()


class SiteCheckError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def login_for_job(job: dict) -> dict | None:
    """The saved login (with permission) for this job's website, if there is one."""
    for cred in get_store().all(CREDENTIALS):
        if cred.get("permission_to_apply") and login_matches_posting(cred, job.get("url"), job.get("company")):
            return cred
    return None


def can_check(job: dict) -> dict:
    """Whether the job page can offer "Check job site" (shown in the app)."""
    if not job.get("url"):
        return {"possible": False, "reason": "This job has no link to its job site."}
    if not login_for_job(job):
        return {"possible": False, "reason": "Save this site's login in Logins and allow Irish to use it."}
    return {"possible": True, "reason": None}


def _driver() -> BrowserDriver:
    return BrowserDriver(
        headless=settings.site_check_headless,
        channel=settings.apply_browser_channel,
        profile_dir=settings.site_check_profile_dir,
        timeout_seconds=settings.apply_step_timeout_seconds,
    )


async def _sign_in_if_asked(driver: BrowserDriver, login: dict) -> bool:
    """Sign in when the page shows a sign-in form. Returns True when it signed in."""
    form = await driver.login_form()
    if not form.get("passwords"):
        return False
    if form["passwords"] >= 2:
        raise SiteCheckError("The site shows a 'Create account' form. Sign in once by hand, then check again.", 409)
    if await driver.captcha():
        raise SiteCheckError("The site asks for a CAPTCHA. Check the status by hand (risk R12).", 409)
    await driver.sign_in(login["username"], login["password"], form)
    if (await driver.login_form()).get("passwords"):
        raise SiteCheckError("Sign-in did not finish (a wrong password or a sign-in code). Check by hand.", 409)
    return True


async def _read_status(job: dict, login: dict) -> dict:
    driver = _driver()
    await driver.start()
    try:
        home = candidate_home_url(job["url"])
        await driver.goto(home or job["url"])
        await driver.settle()
        signed_in = await _sign_in_if_asked(driver, login)
        on_account_page = bool(home)
        if not on_account_page:
            # Generic site: follow its "My applications" link (signing in when asked).
            for _ in range(2):
                link = next((b for b in await driver.buttons() if ACCOUNT_LINK.search(b.get("text") or "")), None)
                if link is None:
                    break
                await driver.click(link)
                signed_in = await _sign_in_if_asked(driver, login) or signed_in
                on_account_page = True
                if status_from_page(await driver.page_text(), job.get("title"))["found_title"]:
                    break
        if not on_account_page:
            raise SiteCheckError("Could not find a 'My applications' page on this site. Check the status by hand.", 404)
        found = status_from_page(await driver.page_text(), job.get("title"))
        return {**found, "signed_in": signed_in, "page": driver.url()}
    finally:
        await driver.close()


def _run(coro):
    # Windows: Playwright starts the browser as a subprocess, which needs the Proactor loop
    # (uvicorn --reload may have switched the default loop to the selector one).
    loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def check_job_site(job_id: str) -> dict:
    """Check one job on its company's website and update its status (forward only)."""
    store = get_store()
    job = store.get(JOBS, job_id)
    if not job:
        raise SiteCheckError("job not found", 404)
    if not job.get("url"):
        raise SiteCheckError("This job has no link to its job site.")
    cred = login_for_job(job)
    if not cred:
        raise SiteCheckError("Save this site's login in Logins and allow Irish to use it, then check again.", 403)
    login = get_login_for_automation(cred["id"])  # refuses without permission
    if not _one_at_a_time.acquire(blocking=False):
        raise SiteCheckError("Another job site check is running. Try again in a moment.", 409)
    try:
        try:
            found = _run(_read_status(job, login))
        except BrowserUnavailable as exc:
            raise SiteCheckError(str(exc), 503) from exc
        except SiteCheckError as exc:
            store.update(JOBS, job_id, {"site_check": {"checked_at": _now(), "error": str(exc)}})
            raise
        except Exception as exc:  # noqa: BLE001 - site down, timeouts
            message = f"Could not read the job site: {(str(exc).splitlines() or [exc.__class__.__name__])[0][:200]}"
            store.update(JOBS, job_id, {"site_check": {"checked_at": _now(), "error": message}})
            raise SiteCheckError(message, 502) from exc
    finally:
        _one_at_a_time.release()

    status = found["status"]
    result = {
        "checked_at": _now(),
        "status_on_site": found["phrase"],
        "row": found["row"],
        "detected_status": status.value if status else None,
        "error": None if status else (
            "This job is not listed on your applications page." if not found["found_title"]
            else "The job is listed, but its status was not clear."
        ),
    }
    store.update(JOBS, job_id, {"site_check": result})
    changed = False
    if status and should_auto_update(job.get("status"), status):
        update_job(job_id, {"status": status.value}, by="site")
        changed = True
    log.info("Job site check for %s: %s", job_id, result["detected_status"] or result["error"])
    updated = store.get(JOBS, job_id) or job
    return {"job_id": job_id, "status_changed": changed, "status": updated.get("status"), "site_check": result,
            "prompt_success_options": ["delete_history", "save_zip", "stop_tracker"]
            if changed and updated.get("status") == "Successful" else None}
