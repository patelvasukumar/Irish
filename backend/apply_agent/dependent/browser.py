"""
C9 - Browser driver for the apply agent (Playwright).

Opens a real, visible browser window on this computer: Google Chrome if it
is installed, else Microsoft Edge, else Playwright's own Chromium. It uses
its own browser profile (data/browser_profile/), so sign-ins on job sites
are remembered between applications and your normal browser is not touched.

Only the apply agent calls this. Every method runs on the agent's own event
loop (see agent_service.py).
"""
from __future__ import annotations

import asyncio
import importlib.util
import logging
import re
import sys
from pathlib import Path

from backend.apply_agent.independent.field_rules import checkbox_value, pick_option
from backend.apply_agent.independent.page_scripts import (
    CAPTCHA_SRCS,
    FIND_BUTTONS,
    LISTBOX_OPTIONS,
    LOGIN_FORM,
    PAGE_ERRORS,
    READ_VALUES,
    SCAN_FIELDS,
)
from backend.apply_agent.independent.site_rules import is_captcha_frame, sign_in_button

log = logging.getLogger(__name__)

# Forms embedded from these job sites (in an iframe) are read as well.
_ATS_FRAME = re.compile(r"greenhouse|lever\.co|myworkdayjobs|workday|ashbyhq|smartrecruiters|icims|taleo|jobvite", re.I)


class BrowserUnavailable(Exception):
    """Playwright or a browser is missing."""


def playwright_installed() -> bool:
    return importlib.util.find_spec("playwright") is not None


INSTALL_HELP = (
    "The apply agent needs Playwright. In the Irish folder run:  pip install playwright  "
    "(it uses Google Chrome or Microsoft Edge if one is installed; otherwise also run:  "
    "python -m playwright install chromium)."
)


def _first_line(exc: BaseException) -> str:
    return (str(exc).strip().splitlines() or [exc.__class__.__name__])[0][:200]


class BrowserDriver:
    def __init__(self, *, headless: bool, channel: str, profile_dir: Path, timeout_seconds: float) -> None:
        self.headless = headless
        self.channel = (channel or "auto").lower()
        self.profile_dir = Path(profile_dir)
        self.timeout_ms = int(timeout_seconds * 1000)
        self.browser_name = ""
        self._pw = None
        self._ctx = None
        self.page = None
        self._frame_of: dict[str, object] = {}
        self._scan_no = 0
        self._known_pages = 0

    # ---- start / stop -------------------------------------------------------
    async def start(self) -> None:
        if not playwright_installed():
            raise BrowserUnavailable(INSTALL_HELP)
        from playwright.async_api import async_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        ignore = self.profile_dir / ".gitignore"
        if not ignore.exists():  # never commit cookies and sign-ins
            ignore.write_text("*\n", encoding="utf-8")

        self._pw = await async_playwright().start()
        channels = {"auto": ["chrome", "msedge", None], "chromium": [None]}.get(self.channel, [self.channel])
        # Playwright starts Chrome with --no-sandbox unless asked not to, and Chrome then shows a
        # yellow "unsupported command-line flag" bar in the window the user watches. Windows and
        # macOS run Chrome's normal sandbox fine; Linux (often root in a container) cannot.
        sandbox_options = [True, False] if sys.platform in ("win32", "darwin") else [False]
        errors = []
        for ch in channels:
            for sandbox in sandbox_options:
                kwargs = {"headless": self.headless, "chromium_sandbox": sandbox}
                if not self.headless:
                    kwargs.update(no_viewport=True, args=["--start-maximized"])
                if ch:
                    kwargs["channel"] = ch
                try:
                    self._ctx = await self._pw.chromium.launch_persistent_context(str(self.profile_dir), **kwargs)
                    self.browser_name = {"chrome": "Google Chrome", "msedge": "Microsoft Edge"}.get(ch or "", "Chromium")
                    break
                except Exception as exc:  # noqa: BLE001 - try without the sandbox, then the next browser
                    errors.append(f"{ch or 'chromium'}: {_first_line(exc)}")
            if self._ctx is not None:
                break
        if self._ctx is None:
            await self._pw.stop()
            self._pw = None
            raise BrowserUnavailable(
                "Could not open Google Chrome, Microsoft Edge or Chromium. Close any browser window the apply "
                "agent left open, or run:  python -m playwright install chromium.  (" + "; ".join(errors) + ")"
            )
        self._ctx.set_default_timeout(self.timeout_ms)
        self.page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
        self._known_pages = len(self._ctx.pages)

    async def close(self) -> None:
        try:
            if self._ctx is not None:
                await self._ctx.close()
        except Exception:  # noqa: BLE001 - the user may have closed it already
            pass
        try:
            if self._pw is not None:
                await self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
        self._ctx = self._pw = self.page = None

    async def is_open(self) -> bool:
        if self._ctx is None:
            return False
        try:
            pages = [p for p in self._ctx.pages if not p.is_closed()]
        except Exception:  # noqa: BLE001 - browser gone
            return False
        if not pages:
            return False
        if self.page is None or self.page.is_closed():
            self.page = pages[-1]
        return True

    # ---- moving around ------------------------------------------------------
    async def goto(self, url: str) -> None:
        await self.page.goto(url, wait_until="domcontentloaded", timeout=max(self.timeout_ms, 45_000))

    def url(self) -> str:
        return self.page.url if self.page else ""

    async def settle(self, extra_ms: int = 700) -> None:
        """Wait until the page is quiet. Follows a new tab if the site opened one."""
        if self._ctx is not None:
            pages = [p for p in self._ctx.pages if not p.is_closed()]
            if len(pages) > self._known_pages and pages:
                self.page = pages[-1]
                await self.page.bring_to_front()
            self._known_pages = len(pages)
        for state, ms in (("domcontentloaded", 15_000), ("networkidle", 5_000)):
            try:
                await self.page.wait_for_load_state(state, timeout=ms)
            except Exception:  # noqa: BLE001 - busy pages never go fully idle
                pass
        await asyncio.sleep(extra_ms / 1000)

    def _frames(self) -> list:
        frames = [self.page.main_frame]
        for f in self.page.frames[1:]:
            try:
                if not f.is_detached() and _ATS_FRAME.search(f.url or ""):
                    frames.append(f)
            except Exception:  # noqa: BLE001
                continue
        return frames

    # ---- reading the page ---------------------------------------------------
    async def page_text(self) -> str:
        parts = []
        for f in self._frames():
            try:
                parts.append(await f.evaluate("() => document.body ? document.body.innerText : ''"))
            except Exception:  # noqa: BLE001
                continue
        return "\n".join(parts)

    async def section_title(self, site: str) -> str | None:
        """Workday: the name of the current step in its progress bar ('My Information')."""
        if site != "workday":
            return None
        try:
            text = await self.page.evaluate(
                "() => { const el = document.querySelector('[data-automation-id=\"progressBarActiveStep\"]');"
                " return el ? (el.innerText || '') : ''; }"
            )
        except Exception:  # noqa: BLE001
            return None
        text = re.sub(r"current step \d+ of \d+", " ", text or "", flags=re.I)
        text = re.sub(r"\s+", " ", text).strip()
        return text or None

    async def scan(self, site: str = "generic") -> list[dict]:
        """Every visible field on the page, in page order."""
        self._scan_no += 1
        fields: list[dict] = []
        self._frame_of = {k: v for k, v in self._frame_of.items() if k.startswith("b")}
        for i, frame in enumerate(self._frames()):
            try:
                found = await frame.evaluate(SCAN_FIELDS, f"s{self._scan_no}x{i}f")
            except Exception as exc:  # noqa: BLE001 - frame navigated away
                log.debug("scan failed in frame %s: %s", i, exc)
                continue
            for f in found:
                self._frame_of[f["id"]] = frame
                fields.append(f)
        title = await self.section_title(site)
        for f in fields:
            if title:
                f["section"] = title
            if f["kind"] == "listbox":
                f["options"] = await self._listbox_options(f)
        return fields

    async def _listbox_options(self, field: dict) -> list[str] | None:
        frame = self._frame_of[field["id"]]
        loc = frame.locator(f'[data-irish-id="{field["id"]}"]')
        try:
            await loc.click(timeout=4000)
            await frame.wait_for_selector('[role="listbox"]', state="visible", timeout=3000)
            await asyncio.sleep(0.3)
            options = await frame.evaluate(LISTBOX_OPTIONS)
        except Exception:  # noqa: BLE001 - not a real dropdown
            options = []
        try:
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.2)
        except Exception:  # noqa: BLE001
            pass
        return options or None

    async def read_values(self, ids: list[str]) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        by_frame: dict[int, tuple[object, list[str]]] = {}
        for fid in ids:
            frame = self._frame_of.get(fid)
            if frame is None:
                out[fid] = None
                continue
            by_frame.setdefault(id(frame), (frame, []))[1].append(fid)
        for frame, group in by_frame.values():
            try:
                out.update(await frame.evaluate(READ_VALUES, group))
            except Exception:  # noqa: BLE001
                out.update({fid: None for fid in group})
        return out

    async def buttons(self) -> list[dict]:
        out: list[dict] = []
        self._frame_of = {k: v for k, v in self._frame_of.items() if not k.startswith("b")}
        for i, frame in enumerate(self._frames()):
            try:
                found = await frame.evaluate(FIND_BUTTONS, f"b{self._scan_no}x{i}b")
            except Exception:  # noqa: BLE001
                continue
            for b in found:
                self._frame_of[b["id"]] = frame
                out.append(b)
        return out

    async def page_errors(self) -> list[str]:
        errors: list[str] = []
        for frame in self._frames():
            try:
                for e in await frame.evaluate(PAGE_ERRORS):
                    if e not in errors:
                        errors.append(e)
            except Exception:  # noqa: BLE001
                continue
        return errors[:8]

    async def captcha(self) -> bool:
        try:
            srcs = await self.page.evaluate(CAPTCHA_SRCS)
        except Exception:  # noqa: BLE001
            return False
        return any(is_captcha_frame(s) for s in srcs)

    async def login_form(self) -> dict:
        for frame in self._frames():
            try:
                found = await frame.evaluate(LOGIN_FORM)
            except Exception:  # noqa: BLE001
                continue
            if found.get("passwords"):
                found["frame"] = frame
                return found
        return {"passwords": 0}

    # ---- doing things -------------------------------------------------------
    async def click(self, button: dict) -> None:
        frame = self._frame_of.get(button["id"], self.page.main_frame)
        loc = frame.locator(f'[data-irish-btn="{button["id"]}"]')
        try:
            await loc.click(timeout=8000)
        except Exception:  # noqa: BLE001 - covered by an overlay (Workday): click through it
            await loc.click(timeout=8000, force=True)
        await self.settle(1200)

    async def sign_in(self, username: str, password: str, login: dict) -> None:
        frame = login.get("frame") or self.page.main_frame
        if login.get("user"):
            await frame.locator('[data-irish-login="user"]').fill(username)
        await frame.locator('[data-irish-login="pw0"]').fill(password)
        button = sign_in_button(await self.buttons())
        if button:
            await self.click(button)
        else:
            await frame.locator('[data-irish-login="pw0"]').press("Enter")
            await self.settle(1500)
        await self.settle(1500)

    async def fill(self, field: dict, value: str) -> str | None:
        """Put one value into one field. Returns an error message, or None when it worked."""
        frame = self._frame_of.get(field["id"])
        if frame is None:
            return "The field is no longer on the page."
        loc = frame.locator(f'[data-irish-id="{field["id"]}"]')
        kind = field.get("kind")
        try:
            if kind == "file":
                await loc.first.set_input_files(value)
            elif kind == "select":
                try:
                    await loc.select_option(label=value, timeout=5000)
                except Exception:  # noqa: BLE001 - some sites use the option value
                    await loc.select_option(value=value, timeout=5000)
            elif kind == "radio":
                options = field.get("options") or []
                choice = pick_option(value, options)
                if choice is None:
                    return f"“{value}” is not one of the choices."
                radio = frame.locator(f'[data-irish-id="{field["id"]}"][data-irish-opt="{options.index(choice)}"]')
                await self._check(frame, radio, True)
            elif kind == "checkbox":
                flag = checkbox_value(value)
                if flag is None:
                    return "Answer Yes or No."
                await self._check(frame, loc, flag)
            elif kind == "listbox":
                await self._pick_listbox(frame, loc, value)
            elif kind == "combo":
                await self._pick_combo(frame, loc, value)
            else:
                await loc.fill(value, timeout=6000)
                await loc.evaluate("el => { el.dispatchEvent(new Event('change', {bubbles: true})); el.blur(); }")
        except Exception as exc:  # noqa: BLE001 - report, the user can fix it in the browser
            return _first_line(exc)
        return None

    async def _check(self, frame, loc, flag: bool) -> None:
        try:
            await loc.set_checked(flag, timeout=3000)
            return
        except Exception:  # noqa: BLE001 - styled boxes hide the real input: click its label
            pass
        el_id = await loc.get_attribute("id")
        if el_id:
            label = frame.locator(f'label[for="{el_id}"]')
            if await label.count():
                await label.first.click(timeout=3000)
                return
        await loc.click(timeout=3000, force=True)

    async def _option(self, frame, value: str):
        """The visible option (in an open dropdown) that matches the value."""
        options = frame.locator('[role="option"]:visible')
        texts = await options.all_inner_texts()
        texts = [re.sub(r"\s+", " ", t).strip() for t in texts]
        choice = pick_option(value, [t for t in texts if t])
        if choice is None:
            return None
        return options.nth(texts.index(choice))

    async def _pick_listbox(self, frame, loc, value: str) -> None:
        await loc.click(timeout=5000)
        await frame.wait_for_selector('[role="listbox"]', state="visible", timeout=4000)
        await asyncio.sleep(0.3)
        option = await self._option(frame, value)
        if option is None:
            await self.page.keyboard.press("Escape")
            raise ValueError(f"“{value}” is not one of the choices.")
        await option.click(timeout=4000)
        await asyncio.sleep(0.4)

    async def _pick_combo(self, frame, loc, value: str) -> None:
        await loc.click(timeout=5000)
        await loc.fill("")
        await loc.press_sequentially(value, delay=25)
        await asyncio.sleep(1.0)
        option = await self._option(frame, value)
        if option is None:
            await loc.press("Enter")  # Workday searches on Enter
            await asyncio.sleep(1.2)
            option = await self._option(frame, value)
        if option is not None:
            await option.click(timeout=4000)
        await asyncio.sleep(0.4)
