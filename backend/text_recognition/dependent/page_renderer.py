"""
Open a job posting link in a real browser with Playwright (flow step 2 of the proposal).

The job posting reader (posting_reader.py) reads a link with a plain HTTP request
first, because that is fast. Some pages build the posting with JavaScript (the
plain request gets an empty page), and some job sites block plain requests
(HTTP 429 from Workday). For those, this file opens the page in an invisible
Chrome / Edge / Chromium window, waits for it to load and returns its HTML.

Safety: every request the page makes is checked with the same rule as the link
itself, so a page can never make the browser open a private or local address.
Only http(s) is allowed, and no file is downloaded.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from typing import Callable
from urllib.parse import urlparse

log = logging.getLogger("irish.page_renderer")

_CHANNELS = {"auto": ["chrome", "msedge", None], "chromium": [None]}
_SKIP_TYPES = {"image", "media", "font"}  # the text is all we need


class RenderUnavailable(Exception):
    """Playwright or a browser is missing, or the page could not be opened."""


def playwright_installed() -> bool:
    return importlib.util.find_spec("playwright") is not None


def render_page(url: str, check_url: Callable[[str], None], timeout: float = 25.0,
                channel: str = "auto") -> tuple[str, str]:
    """
    (final URL, HTML) of the page after its scripts ran. `check_url` raises for an
    address that is not allowed; such requests are blocked.
    """
    if not playwright_installed():
        raise RenderUnavailable("Playwright is not installed (pip install -r requirements.txt).")
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    blocked: list[str] = []

    def guard(route) -> None:
        req = route.request
        if req.resource_type in _SKIP_TYPES:
            route.abort()
            return
        if urlparse(req.url).scheme not in ("http", "https"):
            route.abort()
            return
        try:
            check_url(req.url)
        except Exception:  # noqa: BLE001 - a private or local address: never opened
            blocked.append(req.url)
            route.abort()
            return
        route.continue_()

    ms = int(timeout * 1000)
    sandbox_options = [True, False] if sys.platform in ("win32", "darwin") else [False]
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = None
        for ch in _CHANNELS.get(channel, [channel]):
            for sandbox in sandbox_options:
                try:
                    kwargs = {"headless": True, "chromium_sandbox": sandbox}
                    if ch:
                        kwargs["channel"] = ch
                    browser = pw.chromium.launch(**kwargs)
                    break
                except PlaywrightError as exc:
                    errors.append(f"{ch or 'chromium'}: {str(exc).splitlines()[0][:120]}")
            if browser:
                break
        if browser is None:
            raise RenderUnavailable("No browser for reading the page (" + "; ".join(errors) + ")")
        try:
            context = browser.new_context(accept_downloads=False, locale="en-CA")
            page = context.new_page()
            page.route("**/*", guard)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=ms)
                try:  # the posting is usually there once the network is quiet
                    page.wait_for_load_state("networkidle", timeout=min(ms, 10_000))
                except PlaywrightError:
                    pass
                return page.url, page.content()
            except PlaywrightError as exc:
                raise RenderUnavailable(f"The browser could not open the page: {str(exc).splitlines()[0][:160]}") from exc
        finally:
            browser.close()
