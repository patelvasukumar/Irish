"""
C9 - Job sites: which button starts an application, which one goes to the
next page, which one submits, and how a "thank you, it was sent" page
looks (pure rules, no imports from other app files).
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

SITES = ("workday", "greenhouse", "lever", "ashby", "smartrecruiters", "generic")


def detect_site(url: str | None) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    if "myworkdayjobs" in host or "workday" in host:
        return "workday"
    if "greenhouse" in host:
        return "greenhouse"
    if "lever.co" in host:
        return "lever"
    if "ashbyhq" in host:
        return "ashby"
    if "smartrecruiters" in host:
        return "smartrecruiters"
    return "generic"


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


# Buttons that start an application on a job page, best first.
# On Workday, "Autofill with Resume" lets Workday read the tailored resume
# and fill the experience and education pages by itself.
_START = [
    re.compile(r"^autofill with (resume|r[ée]sum[ée])$"),
    re.compile(r"^apply manually$"),
    re.compile(r"^(apply now|apply for this (job|position|role)|apply to this job|start (your |my )?application|"
               r"begin application|i'?m interested|easy apply)$"),
    re.compile(r"^apply$"),
]
_SUBMIT = re.compile(
    r"^(submit|submit (my |your )?application|send( my)? application|send|submit and finish|finish|"
    r"complete (my |your )?application|apply|apply now)$"
)
_NEXT = re.compile(r"^(next|continue|save and continue|save & continue|next step|next page|proceed|review)$")
_NEVER = re.compile(
    r"back|previous|cancel|save for later|save as draft|sign in|log ?in|sign up|create account|upload|"
    r"\badd\b|delete|remove|search|close|withdraw|edit|download|share|print|accept (all )?cookies"
)


def start_button(buttons: list[dict]) -> dict | None:
    """The button/link that opens the application form (None if there is none)."""
    best: tuple[int, dict] | None = None
    for b in buttons:
        text = _clean(b.get("text"))
        if not text or len(text) > 40:
            continue
        aid = (b.get("automation_id") or "").lower()
        rank = None
        if aid == "autofillwithresume":
            rank = 0
        elif aid == "applymanually":
            rank = 1
        elif aid == "adventurebutton":
            rank = 3
        else:
            for i, pattern in enumerate(_START):
                if pattern.match(text):
                    rank = i
                    break
        if rank is not None and (best is None or rank < best[0]):
            best = (rank, b)
    return best[1] if best else None


def nav_buttons(buttons: list[dict]) -> dict[str, dict | None]:
    """{"submit": button | None, "next": button | None} on a form page."""
    submit = nxt = None
    for b in buttons:
        text = _clean(b.get("text"))
        aid = (b.get("automation_id") or "").lower()
        if not text or len(text) > 40 or _NEVER.search(text):
            continue
        if aid == "bottom-navigation-next-button":  # Workday: same button says Next / Submit
            if _SUBMIT.match(text):
                submit = submit or b
            else:
                nxt = nxt or b
            continue
        if _SUBMIT.match(text) or (text.startswith("submit") and len(text) < 30):
            submit = submit or b
        elif _NEXT.match(text):
            nxt = nxt or b
    return {"submit": submit, "next": nxt}


def sign_in_button(buttons: list[dict]) -> dict | None:
    for b in buttons:
        text = _clean(b.get("text"))
        aid = (b.get("automation_id") or "").lower()
        if aid in ("signinsubmitbutton", "click_filter") and "sign in" in (text or "sign in"):
            return b
        if re.match(r"^(sign in|log ?in|continue|next)$", text):
            return b
    return None


def sign_in_link(buttons: list[dict]) -> dict | None:
    """On a 'Create Account' page: the link to the sign-in form instead."""
    for b in buttons:
        text = _clean(b.get("text"))
        aid = (b.get("automation_id") or "").lower()
        if aid == "signinlink" or re.match(r"^(sign in|already have an account\??( sign in)?|log ?in)$", text):
            return b
    return None


_DONE = re.compile(
    r"application (has been |was )?(successfully )?(submitted|received|sent|complete)|"
    r"thanks? (you )?for (applying|your application|submitting)|"
    r"we('ve| have) received your application|successfully (submitted|applied)|"
    r"your application (is|was) (complete|in)|you('ve| have) (successfully )?applied"
)


def looks_submitted(page_text: str | None) -> bool:
    return bool(_DONE.search(_clean(page_text)[:20_000]))


def is_captcha_frame(src: str | None) -> bool:
    """A CAPTCHA the user has to solve (not the invisible reCAPTCHA badge)."""
    s = (src or "").lower()
    if "recaptcha" in s:
        return "bframe" in s or ("anchor" in s and "size=invisible" not in s)
    return "hcaptcha" in s or "challenges.cloudflare.com" in s or "arkoselabs" in s or "funcaptcha" in s
