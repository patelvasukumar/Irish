"""
C9 - Which value goes into which form field (pure rules, no imports from
other app files).

The browser driver reads every field on the page into a small dict:

    {"id": "s1f3", "kind": "text", "label": "First Name", "required": True,
     "options": None, "value": "", "section": "My Information", ...}

`plan_field()` decides, for one field, where its value comes from:

    profile      the Profile form (name, email, phone, address ...)
    default      a safe Canada default (country, phone type)
    saved        an answer the user saved earlier ("Saved answers")
    resume_file  the tailored resume (file upload)
    cover_letter the cover letter text or file
    site         the site already filled it (e.g. Workday read the resume)
    ai           written by the AI model from the resume (shown in yellow)
    you          typed by the user in Irish
    empty        optional and unknown: left empty
    manual       the user must do it in the browser (e.g. upload a transcript)

Personal, legal and "I agree" questions are never guessed: they are asked,
or taken from an answer the user saved themselves.
"""
from __future__ import annotations

import re

# Field kinds the browser driver reports.
TEXT_KINDS = ("text", "email", "tel", "url", "number", "date", "textarea", "combo")
CHOICE_KINDS = ("select", "radio", "listbox")
KINDS = TEXT_KINDS + CHOICE_KINDS + ("checkbox", "file")

SOURCES = (
    "profile", "default", "saved", "resume_file", "cover_letter", "site",
    "ai", "you", "empty", "manual",
)

# Question categories
PROFILE, SENSITIVE, LEGAL, CONSENT, QUESTION, FILE = (
    "profile", "sensitive", "legal", "consent", "question", "file",
)

PROVINCES = {
    "ON": "Ontario", "QC": "Quebec", "BC": "British Columbia", "AB": "Alberta",
    "MB": "Manitoba", "SK": "Saskatchewan", "NS": "Nova Scotia", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "PE": "Prince Edward Island",
    "NT": "Northwest Territories", "YT": "Yukon", "NU": "Nunavut",
}

# ---- question types that are never guessed ------------------------------------
_SENSITIVE = re.compile(
    r"\bgender\b|\bsex\b|pronoun|\brace\b|ethnic|indigenous|aboriginal|first nations|m[eé]tis|inuit|"
    r"visible minorit|racial|disabilit|disabled|veteran|military status|armed forces|sexual orientation|"
    r"lgbt|transgender|religio|marital|date of birth|birth ?date|\bdob\b|\bage\b|"
    r"social insurance|\bsin\b|\bssn\b|social security|passport|driver'?s? licen[cs]e|"
    r"criminal|convicted|conviction",
    re.I,
)
# Numbers the app must never store, even when the user types them in.
_NEVER_SAVE = re.compile(
    r"social insurance|\bsin\b|\bssn\b|social security|passport|driver'?s? licen[cs]e|"
    r"bank|credit card|account number|routing|transit number",
    re.I,
)
_LEGAL = re.compile(
    r"authori[sz]ed to work|authori[sz]ation to work|legally (authori|entitled|eligible|able|permitted)|"
    r"eligib(le|ility) to work|work permit|right to work|sponsor|\bvisa\b|citizen|permanent resident|"
    r"immigration|background check|non-?compete|previously (worked|been employed|employed)|"
    r"former employee|ever (worked|been employed)|currently employed (by|with)|relatives?\b|"
    r"related to (an|any) (employee|staff)|conflict of interest|18 years|age of majority|over the age|"
    r"security clearance|offen[cs]e",
    re.I,
)
_CONSENT = re.compile(
    r"\bagree\b|\bconsent\b|acknowledge|\bcertify\b|\battest\b|terms (and|of)|privacy (policy|notice|statement)|"
    r"\bi (confirm|understand|have read|accept)\b|declaration",
    re.I,
)

# ---- profile fields -------------------------------------------------------------
# (profile key, label pattern, exclude pattern). Order matters: first match wins.
_PROFILE_RULES: list[tuple[str, str, str | None]] = [
    ("phone_type", r"phone (device )?type|type of phone|device type", None),
    ("phone_code", r"phone code|country code|dialing code|calling code", None),
    ("email", r"e-?mail", None),
    ("preferred_name", r"preferred (first )?name|nick ?name", None),
    ("first_name", r"first name|given name|forename|^first$", r"middle"),
    ("last_name", r"last name|surname|family name|^last$", None),
    ("full_name", r"full name|legal name|^name$|^your name$|candidate name", None),
    ("phone", r"phone|mobile|cell|telephone", r"\btype\b|\bcode\b|extension|\bext\b"),
    ("address", r"address( line)? ?1|street|^address$|mailing address|home address|street address",
     r"e-?mail|line ?2|\bip\b"),
    ("city", r"\bcity\b|\btown\b|municipality", None),
    ("postal_code", r"postal|\bzip\b", None),
    ("country", r"countr", r"phone|code|citizen"),
    ("province", r"province|\bstate\b|territory|\bregion\b", r"countr"),
    ("linkedin", r"linked ?in", None),
    ("github", r"git ?hub", None),
    ("website", r"website|portfolio|personal (site|url|page)|^url$", None),
    ("current_company", r"current (company|employer)|most recent (company|employer)", None),
    ("current_title", r"current (job )?title|current position|most recent (job )?title", None),
    ("school", r"school|university|college|institution", r"high school"),
    ("degree", r"degree|field of study|program of study|area of study|\bmajor\b|credential|diploma", None),
]
_PROFILE_COMPILED = [
    (key, re.compile(inc, re.I), re.compile(exc, re.I) if exc else None) for key, inc, exc in _PROFILE_RULES
]
# The browser's autocomplete hints are the most reliable signal when a site sets them.
_AUTOCOMPLETE = {
    "given-name": "first_name", "family-name": "last_name", "name": "full_name",
    "email": "email", "tel": "phone", "tel-national": "phone",
    "address-line1": "address", "street-address": "address", "address-level2": "city",
    "address-level1": "province", "postal-code": "postal_code",
    "country": "country", "country-name": "country", "nickname": "preferred_name",
    "organization": "current_company", "organization-title": "current_title", "url": "website",
}
# Safe defaults (Irish is for jobs in Canada). Shown as "Irish default" in the review.
DEFAULTS = {"country": "Canada", "phone_code": "Canada", "phone_type": "Mobile"}

_COVER = re.compile(r"cover ?letter|letter of (interest|intent|motivation)", re.I)
_RESUME = re.compile(r"resume|résumé|\bcv\b|curriculum", re.I)

_PLACEHOLDER = re.compile(r"^(select( one)?|choose( one)?|please select|--+.*|none selected)$", re.I)
_YES = {"yes", "y", "true", "1", "oui", "i do", "i am"}
_NO = {"no", "n", "false", "0", "non", "i do not", "i am not"}


# ---- helpers ------------------------------------------------------------------
def clean_label(label: str | None) -> str:
    """'First Name*' / 'Country select one required' -> 'First Name' / 'Country'."""
    text = re.sub(r"\s+", " ", (label or "").replace("*", " ")).strip()
    text = re.sub(r"\b(select one|required|\(required\)|\(optional\))\s*$", "", text, flags=re.I).strip()
    text = re.sub(r"\bselect one\b", "", text, flags=re.I).strip()
    return text.rstrip(":").strip()


def question_key(label: str | None) -> str:
    """The key a saved answer is stored under: lower case, no punctuation."""
    text = clean_label(label).lower()
    text = re.sub(r"[^a-z0-9à-ÿ]+", " ", text)
    text = re.sub(r"\b(optional|required)\b", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:200]


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9à-ÿ+]+", " ", (value or "").lower())).strip()


def is_placeholder(value: str | None) -> bool:
    return bool(_PLACEHOLDER.match((value or "").strip()))


def category(label: str | None, kind: str = "text") -> str:
    text = clean_label(label)
    if kind == "file":
        return FILE
    if kind in ("checkbox",) + CHOICE_KINDS and _CONSENT.search(text):
        return CONSENT
    if _SENSITIVE.search(text):
        return SENSITIVE
    if _LEGAL.search(text):
        return LEGAL
    return PROFILE if profile_key(text) else QUESTION


def can_save(label: str | None, kind: str = "text") -> bool:
    """'I agree' answers and ID / bank numbers are never saved for next time."""
    return category(label, kind) != CONSENT and not _NEVER_SAVE.search(clean_label(label))


def profile_key(label: str | None, autocomplete: str | None = None) -> str | None:
    hint = (autocomplete or "").strip().lower().split(" ")[-1] if autocomplete else ""
    if hint in _AUTOCOMPLETE:
        return _AUTOCOMPLETE[hint]
    text = clean_label(label)
    if not text:
        return None
    for key, inc, exc in _PROFILE_COMPILED:
        if inc.search(text) and not (exc and exc.search(text)):
            return key
    return None


def file_role(label: str | None) -> str | None:
    text = clean_label(label)
    if _COVER.search(text):
        return "cover_letter"
    if _RESUME.search(text) or not text or re.search(r"attach|upload|drop|select files?", text, re.I):
        return "resume"
    return None


def profile_values(profile: dict | None) -> dict[str, str]:
    """Flat values the rules can use, taken from the Profile form."""
    p = profile or {}
    full = (p.get("full_name") or "").strip()
    parts = full.split()
    first = parts[0] if parts else ""
    last = " ".join(parts[1:]) if len(parts) > 1 else ""
    province = (p.get("province") or "").strip()
    province = PROVINCES.get(province.upper(), province)
    jobs = p.get("experience") or []
    current = next((j for j in jobs if not (j.get("end") or "").strip()
                    or (j.get("end") or "").strip().lower() in ("present", "now", "current")), None)
    schools = p.get("education") or []
    school = schools[0] if schools else {}
    values = {
        "full_name": full, "first_name": first, "last_name": last, "preferred_name": first,
        "email": (p.get("email") or "").strip(), "phone": (p.get("phone") or "").strip(),
        "address": (p.get("address") or "").strip(), "city": (p.get("city") or "").strip(),
        "province": province, "postal_code": (p.get("postal_code") or "").strip().upper(),
        "country": (p.get("country") or "").strip(),
        "linkedin": (p.get("linkedin") or "").strip(), "github": (p.get("github") or "").strip(),
        "website": (p.get("github") or p.get("linkedin") or "").strip(),
        "current_company": (current or {}).get("company", "").strip() if current else "",
        "current_title": (current or {}).get("title", "").strip() if current else "",
        "school": (school.get("institution") or "").strip(),
        "degree": (school.get("credential") or "").strip(),
    }
    return {k: v for k, v in values.items() if v}


def pick_option(value: str | None, options: list[str] | None) -> str | None:
    """
    The option that matches a value ("ON" -> "Ontario", "y" -> "Yes",
    "Canada" -> "Canada (+1)"). With no option list, the value itself.
    """
    if value is None or not str(value).strip():
        return None
    if not options:
        return str(value).strip()
    v = _norm(str(value))
    normed = [(o, _norm(o)) for o in options if o and not is_placeholder(o)]
    for o, n in normed:
        if n == v:
            return o
    if v in _YES or v in _NO:
        want = "yes" if v in _YES else "no"
        for o, n in normed:
            if n == want or n.startswith(want + " "):
                return o
        return None
    names = {v}
    if v.upper() in PROVINCES:
        names.add(_norm(PROVINCES[v.upper()]))
    for abbr, full in PROVINCES.items():
        if _norm(full) == v:
            names.add(abbr.lower())
    for o, n in normed:
        if n in names:
            return o
    starts = [o for o, n in normed if any(n.startswith(x + " ") or x.startswith(n + " ") for x in names)]
    if starts:
        return min(starts, key=len)
    contains = [o for o, n in normed if len(v) >= 3 and re.search(rf"\b{re.escape(v)}\b", n)]
    if contains:
        return min(contains, key=len)
    return None


def checkbox_value(value: str | None) -> bool | None:
    v = _norm(value)
    if v in _YES or v in ("checked", "on", "agree", "i agree"):
        return True
    if v in _NO or v in ("unchecked", "off", ""):
        return False
    return None


# ---- the plan for one field ---------------------------------------------------
def _ask(field: dict, cat: str, reason: str, suggestion: str | None = None) -> dict:
    return {
        "value": suggestion or "", "source": None, "ask": True, "reason": reason,
        "can_save": cat != CONSENT and can_save(field.get("label"), field.get("kind", "text")),
        "save_default": cat not in (SENSITIVE, CONSENT),
    }


def _choice_ok(field: dict, value: str) -> str | None:
    """A value for a choice field must be one of its options."""
    kind = field.get("kind")
    if kind in CHOICE_KINDS:
        return pick_option(value, field.get("options"))
    if kind == "checkbox":
        flag = checkbox_value(value)
        return None if flag is None else ("Yes" if flag else "No")
    return value


def plan_field(field: dict, profile_vals: dict[str, str], saved: dict[str, str],
               has_cover_letter: bool = False) -> dict:
    """
    Decide where one field's value comes from. Returns the field plus:
    value, source, ask (needs the user), reason, category, key,
    can_save, save_default, ai (try the AI model first), file_role.
    """
    label = clean_label(field.get("label"))
    kind = field.get("kind", "text")
    required = bool(field.get("required"))
    cat = category(label, kind)
    key = question_key(label)
    base = {**field, "label": label or "(no label)", "category": cat, "key": key,
            "sensitive": cat == SENSITIVE, "ai": False, "file_role": None}

    def done(value: str, source: str, **extra) -> dict:
        return {**base, "value": value, "source": source, "ask": False, "reason": "",
                "can_save": False, "save_default": False, **extra}

    def ask(reason: str, suggestion: str | None = None) -> dict:
        return {**base, **_ask(field, cat, reason, suggestion)}

    current = (field.get("value") or "").strip()
    if current and not is_placeholder(current) and not (kind == "checkbox" and cat == CONSENT):
        return done(current, "site")

    if kind == "file":
        role = file_role(label)
        if role == "resume":
            return done("", "resume_file", file_role="resume")
        if role == "cover_letter" and has_cover_letter:
            return done("", "cover_letter", file_role="cover_letter")
        return done("", "manual" if required else "empty")

    if cat == CONSENT:
        if not required:
            return done("", "empty")
        return ask("You must agree to this yourself. Irish never accepts terms for you.")

    if cat in (SENSITIVE, LEGAL):
        if key in saved:
            ok = _choice_ok(field, saved[key])
            if ok is not None:
                return done(ok, "saved")
        if not required:
            return done("", "empty")
        why = ("This is a personal question. Irish never guesses it." if cat == SENSITIVE
               else "This is a legal question. Irish never guesses it.")
        return ask(why)

    # A checkbox is a statement ("I have a preferred name"), never a profile value.
    pkey = profile_key(label, field.get("autocomplete")) if kind != "checkbox" else None
    if pkey:
        value = profile_vals.get(pkey)
        source = "profile"
        if not value and pkey in DEFAULTS:
            value, source = DEFAULTS[pkey], "default"
        if value and pkey == "city" and kind == "combo" and profile_vals.get("province"):
            # Type-to-search boxes: "Ottawa, Ontario" finds the right Ottawa.
            value = f"{value}, {profile_vals['province']}"
        if value:
            ok = _choice_ok(field, value)
            if ok is not None:
                return done(ok, source)
            if key in saved and _choice_ok(field, saved[key]) is not None:
                return done(_choice_ok(field, saved[key]), "saved")
            if not required:
                return done("", "empty")
            return ask(f"Your profile says “{value}”, which is not one of the choices.")

    if key in saved:
        ok = _choice_ok(field, saved[key])
        if ok is not None:
            return done(ok, "saved")

    if _COVER.search(label) and kind in ("textarea", "text") and has_cover_letter:
        return done("", "cover_letter", file_role="cover_letter_text")

    if not required:
        return done("", "empty")
    if kind == "textarea":
        return {**ask("Irish has no answer for this yet."), "ai": True}
    if pkey:
        return ask("This is missing from your profile. Add it here, or in the Profile tab.")
    return ask("Irish has no answer for this yet.")


def display_value(item: dict) -> str:
    """Short text for one row of the review card."""
    source = item.get("source")
    if source == "empty":
        return "Left empty" if item.get("required") else "Left empty (optional)"
    if source == "manual":
        return "Upload this yourself in the browser window"
    value = (item.get("value") or "").strip()
    if item.get("kind") == "checkbox":
        flag = checkbox_value(value)
        return "Checked" if flag else "Not checked"
    return value or "(empty)"


def group_sections(fields: list[dict], fallback: str = "Application form") -> list[tuple[str, list[dict]]]:
    """
    Fields in page order -> [(section title, fields)]. Neighbouring fields
    with the same heading form one section; a one-field section joins the
    section before it, so the user is not asked to review every single field.
    """
    groups: list[tuple[str, list[dict]]] = []
    for f in fields:
        title = (f.get("section") or "").strip() or fallback
        if groups and groups[-1][0] == title:
            groups[-1][1].append(f)
        else:
            groups.append((title, [f]))
    merged: list[tuple[str, list[dict]]] = []
    for title, items in groups:
        if merged and len(items) < 2:
            merged[-1][1].extend(items)
        else:
            merged.append((title, list(items)))
    if len(merged) > 1 and len(merged[0][1]) < 2:
        first = merged.pop(0)
        merged[0] = (first[0], first[1] + merged[0][1])
    return merged
