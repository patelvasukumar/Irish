"""
Browser test of the whole demo (B10: "all demo steps pass twice in a row").

Clicks through the real web app in a browser, the way the presenter does:
Logins (C8) -> Profile -> Tailor: resume, job link (C1), skill match (C1 + C4),
tailored resume (C2), save to History -> apply agent on the demo website (C8 + C9)
-> Tracker: test email (C7), filters, notes, job site check (C7 + C8),
Successful options, ZIP -> screenshot posting (C3) -> Settings -> phone size.

It starts its OWN backend on port 8010 with an empty, temporary data folder, so
your real tracker, logins and history are never touched. Only the web app has
to be running:

    python -m start.web                                  (terminal 1)
    python -m testing.e2e.run_browser_demo               (terminal 2)

Options:  --rounds 2 (default)   --shots testing/photo/<date>   --show (watch the browser)
          --web http://localhost:8081   --port 8010
Needs Playwright (in requirements.txt) and Google Chrome, Microsoft Edge or
Playwright's Chromium (python -m playwright install chromium).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
RESUME = ROOT / "data" / "resumes" / "sample_resume.txt"
SCREENSHOT = ROOT / "data" / "postings" / "sample_posting_screenshot.png"
DEMO_LOGIN = ("demo@maplesoftware.test", "IrishDemo-2026")


class Run:
    def __init__(self, page, api: str, shots: Path | None, round_no: int) -> None:
        self.page, self.api, self.shots, self.round_no = page, api, shots, round_no
        self.passed: list[str] = []
        self.failed: list[str] = []
        self.n = 0

    # ---- helpers ---------------------------------------------------------------
    def check(self, ok: bool, what: str) -> bool:
        (self.passed if ok else self.failed).append(what)
        print(f"  {'PASS' if ok else 'FAIL'}  {what}")
        return ok

    async def shot(self, name: str) -> None:
        if self.shots:
            self.n += 1
            await self.page.screenshot(path=str(self.shots / f"round{self.round_no}_{self.n:02d}_{name}.png"))

    async def go(self, path: str) -> None:
        await self.page.goto(WEB + path, wait_until="networkidle", timeout=120_000)
        await self.page.wait_for_timeout(600)

    async def text(self) -> str:
        return await self.page.inner_text("body")

    async def button(self, name: str, exact: bool = False, last: bool = False) -> None:
        loc = self.page.get_by_role("button", name=name, exact=exact)
        loc = loc.last if last else loc.first
        await loc.wait_for(state="visible", timeout=20_000)
        await loc.click()
        await self.page.wait_for_timeout(400)

    async def tab(self, name: str) -> None:
        await self.page.get_by_role("tab", name=name, exact=True).first.click()
        await self.page.wait_for_timeout(300)

    async def field(self, label: str, value: str) -> None:
        await self.page.get_by_label(label, exact=True).first.fill(value)

    async def wait_for(self, text: str, seconds: float = 20) -> bool:
        try:
            await self.page.get_by_text(text).first.wait_for(state="visible", timeout=seconds * 1000)
            return True
        except Exception:  # noqa: BLE001 - reported by the caller
            return False

    async def get(self, path: str):
        async with httpx.AsyncClient(timeout=60) as c:
            return (await c.get(self.api + "/api" + path)).json()

    # ---- the demo steps --------------------------------------------------------------
    async def logins(self) -> None:
        await self.go("/credentials")
        await self.button("Add company credential")
        await self.field("Company *", "Maple Software")
        await self.field("Website link *", f"{self.api}/demo-site/")
        await self.field("Username or email *", DEMO_LOGIN[0])
        await self.field("Password *", DEMO_LOGIN[1])
        await self.page.get_by_role("switch").last.click()  # permission to open the site and apply
        await self.button("Save credential", exact=True, last=True)
        await self.page.wait_for_timeout(800)
        creds = await self.get("/credentials")
        self.check(len(creds) == 1 and creds[0]["permission_to_apply"], "C8 Logins: login saved with permission")
        self.check("password" not in creds[0], "C8 Logins: the password is never sent back")

    async def profile(self) -> None:
        await self.go("/profile")
        for label, value in [("Full name *", "Alex Martin"), ("Email address", "alex.martin@example.com"),
                             ("Phone number", "613-555-0142"), ("City", "Ottawa"), ("Province", "ON"),
                             ("Postal code", "K2G 1V8"), ("Skills", "Python, React, SQL, Git")]:
            await self.field(label, value)
        await self.button("Save profile")
        await self.page.wait_for_timeout(800)
        self.check((await self.get("/profile")).get("full_name") == "Alex Martin", "Profile form saves")

    async def tailor(self) -> None:
        page = self.page
        await self.go("/")
        await self.button("Choose resume")
        async with page.expect_file_chooser() as chooser:
            await self.button("Choose file")
        await (await chooser.value).set_files(str(RESUME))
        await page.wait_for_timeout(1500)
        self.check("sample_resume.txt" in await self.text(), "C1 resume uploaded and read")
        await self.tab("Link")
        await self.field("Job posting link", f"{self.api}/demo-site/")
        await self.button("Read posting")
        ok = await self.wait_for("Closest role in the skill graph")
        body = await self.text()
        self.check(ok and "Maple Software" in body, "C1 job posting read from its link")
        self.check("MATCHING SKILLS" in body.upper() and "RELATED SKILLS" in body.upper(), "C1 + C4 skill match with graph")
        await self.shot("skill_match")
        await self.button("Write tailored resume")
        self.check(await self.wait_for("File name"), "C2 tailored resume written")
        await self.tab("PDF")
        await self.button("Save", exact=True)
        await page.wait_for_timeout(1500)
        history = await self.get("/history")
        self.check(any(h["format"] == "pdf" for h in history), "History: saved as PDF in history/<company>/")
        await self.shot("tailored")

    async def apply_agent(self) -> None:
        page = self.page
        await page.get_by_role("button", name="Maple Software").first.click()
        await self.button("Open job portal to apply")
        seen: list[str] = []
        for _ in range(120):
            await page.wait_for_timeout(1000)
            body = await self.text()
            if "Irish needs your answers" in body:
                seen.append("answers")
                await self._answer(page)
            elif "All correct, continue" in body:
                seen.append("review")
                await self.shot("agent_review")
                await self.button("All correct, continue")
            elif "Submit this application?" in body:
                seen.append("submit")
                await page.wait_for_timeout(600)
                await self.shot("agent_submit")
                await self.button("Submit application")
            elif "Submitted – moved to the Job Tracker" in body or "Apply agent: Submitted" in body:
                seen.append("done")
                break
            elif "Apply agent: Failed" in body or "Apply agent: Stopped" in body:
                break
        self.check("review" in seen, "C9 apply agent: 'is this correct?' after a section")
        self.check("submit" in seen, "C9 apply agent: asks before it submits")
        self.check("done" in seen, "C9 apply agent: application submitted")
        jobs = (await self.get("/tracker/jobs"))["jobs"]
        self.check(any((j.get("url") or "").endswith("/demo-site/") for j in jobs), "Submitted job is in the Tracker")

    async def _answer(self, page) -> None:
        """Answer the agent's questions like the presenter would."""
        for choice in ("Yes", "LinkedIn"):
            buttons = page.get_by_role("button", name=choice, exact=True)
            for i in range(await buttons.count()):
                try:
                    await buttons.nth(i).click(timeout=1500)
                except Exception:  # noqa: BLE001 - not every question has this choice
                    pass
        boxes = page.locator("textarea:visible, input[type=text]:visible")
        for i in range(await boxes.count()):
            box = boxes.nth(i)
            try:
                label = (await box.get_attribute("aria-label")) or ""
                if not label.startswith("Find a choice") and await box.input_value() == "":
                    await box.fill("I enjoy building web apps and Maple Software's products.")
            except Exception:  # noqa: BLE001
                pass
        await self.button("Send answers")

    async def tracker(self) -> None:
        page = self.page
        await self.go("/tracker")
        await self.button("Test email")
        await self.button("Send", exact=True)
        self.check(await self.wait_for("Status changed to Interview in progress"), "C7 test email moves the job to Interview")
        await self.button("Filters")
        await page.get_by_role("button", name="Ottawa", exact=True).first.click()
        await page.wait_for_timeout(800)
        self.check("Junior Full Stack Developer" in await self.text(), "Tracker filter by city")
        await self.shot("tracker")
        await page.get_by_text("Junior Full Stack Developer").first.click()
        await page.wait_for_timeout(1200)
        await page.get_by_placeholder("Interview date, contact person, salary…").fill("Interview on Tuesday")
        await self.button("Save notes")
        await page.wait_for_timeout(600)
        job = (await self.get("/tracker/jobs"))["jobs"][0]
        self.check(job["notes"].startswith("Interview on Tuesday"), "Tracker notes saved")
        await self.button("Check job site")
        self.check(await self.wait_for("The job site says", 60), "C7 + C8 job site check signs in and reads the status")
        await self.shot("job_site_check")
        await page.get_by_role("button", name="Successful").first.click()
        self.check(await self.wait_for("Congratulations"), "Successful shows the delete / ZIP / stop options")
        async with page.expect_download() as download:
            await page.get_by_text("Save as ZIP archive").first.click()
        path = Path(tempfile.mkdtemp()) / "tracker.zip"
        await (await download.value).save_as(path)
        self.check("jobs.csv" in zipfile.ZipFile(path).namelist(), "Tracker history saved as a ZIP archive")

    async def screenshot_posting(self) -> None:
        page = self.page
        await self.go("/")
        await self.button("New application")
        await page.wait_for_timeout(600)
        if "Choose a resume" not in await self.text():
            await self.button("Choose resume")
        await self.button("Use profile")
        await page.wait_for_timeout(800)
        await self.tab("Screenshot")
        async with page.expect_file_chooser() as chooser:
            await self.button("Choose screenshot")
        await (await chooser.value).set_files(str(SCREENSHOT))
        ok = await self.wait_for("Read from screenshot", 60)
        self.check(ok and "Northern Lights Analytics" in await self.text(), "C3 job posting read from a screenshot")
        await self.shot("screenshot_posting")

    async def settings_and_phone(self) -> None:
        await self.go("/settings")
        self.check(await self.wait_for("Connection successful"), "Settings: backend connected")
        await self.page.set_viewport_size({"width": 390, "height": 844})
        for path in ("/", "/tracker", "/credentials", "/profile", "/history"):
            await self.go(path)
            wide = await self.page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            self.check(not wide, f"Phone size {path}: fits the screen")
        await self.page.set_viewport_size({"width": 1366, "height": 900})


def start_backend(port: int, data: Path) -> subprocess.Popen:
    env = {**os.environ,
           "LOCAL_STORE_FILE": str(data / "store.json"), "HISTORY_DIR": str(data / "history"),
           "CREDENTIAL_KEY_FILE": str(data / "cred.key"), "DATABASE_URL": "",
           "APPLY_BROWSER_PROFILE_DIR": str(data / "browser_profile"),
           "SITE_CHECK_PROFILE_DIR": str(data / "browser_profile_tracker"),
           "APPLY_BROWSER_HEADLESS": "true", "APPLY_KEEP_OPEN_MINUTES": "0",
           "MAILBOX_CHECK_MINUTES": "0", "IMAP_USER": "", "IMAP_PASSWORD": "", "MAILBOX_PROVIDER": "imap",
           # Never touch your real Neo4j graph or Google Cloud bucket.
           "NEO4J_URI": "", "GCS_BUCKET": "",
           "LLM_PROVIDER": os.environ.get("E2E_LLM_PROVIDER", "stub")}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    for _ in range(60):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).status_code == 200:
                return proc
        except httpx.HTTPError:
            time.sleep(1)
    proc.terminate()
    raise SystemExit("The test backend did not start.")


async def launch(pw, show: bool):
    for channel in ("chrome", "msedge", None):
        try:
            return await pw.chromium.launch(channel=channel, headless=not show) if channel else \
                await pw.chromium.launch(headless=not show)
        except Exception:  # noqa: BLE001 - try the next browser
            continue
    raise SystemExit("No browser found. Run:  python -m playwright install chromium")


async def one_round(round_no: int, args) -> Run:
    from playwright.async_api import async_playwright

    data = Path(tempfile.mkdtemp(prefix="irish_e2e_"))
    proc = start_backend(args.port, data)
    api = f"http://127.0.0.1:{args.port}"
    print(f"\nRound {round_no}: test backend {api}, empty data folder {data}")
    try:
        async with async_playwright() as pw:
            browser = await launch(pw, args.show)
            ctx = await browser.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
            # The web app talks to the test backend, not to yours (Settings -> Backend address).
            await ctx.add_init_script(f"localStorage.setItem('irish.apiUrl', '{api}')")
            run = Run(await ctx.new_page(), api, args.shots, round_no)
            for step in (run.logins, run.profile, run.tailor, run.apply_agent, run.tracker,
                         run.screenshot_posting, run.settings_and_phone):
                try:
                    await step()
                except Exception as exc:  # noqa: BLE001 - one broken step must not hide the others
                    run.check(False, f"{step.__name__}: {str(exc).splitlines()[0][:160]}")
                    await run.shot(f"error_{step.__name__}")
            await browser.close()
        return run
    finally:
        proc.terminate()
        proc.wait(timeout=20)
        shutil.rmtree(data, ignore_errors=True)


def main() -> int:
    global WEB
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--web", default="http://localhost:8081", help="address of the running web app")
    parser.add_argument("--port", type=int, default=8010, help="port for the test backend")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--shots", type=Path, help="folder for screenshots, e.g. testing/photo/2026-12-07")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    args = parser.parse_args()
    WEB = args.web.rstrip("/")
    try:
        httpx.get(WEB, timeout=5)
    except httpx.HTTPError:
        print(f"The web app is not running at {WEB}. Start it first:  python -m start.web")
        return 2
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    totals = []
    for r in range(1, args.rounds + 1):
        run = asyncio.run(one_round(r, args))
        totals.append((len(run.passed), len(run.failed)))
        print(f"Round {r}: {len(run.passed)} passed, {len(run.failed)} failed")
    ok = all(f == 0 for _, f in totals)
    print(f"\n{'ALL DEMO STEPS PASSED' if ok else 'SOME STEPS FAILED'} in {args.rounds} round(s) in a row: {totals}")
    return 0 if ok else 1


WEB = "http://localhost:8081"

if __name__ == "__main__":
    sys.exit(main())
