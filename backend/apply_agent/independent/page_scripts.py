"""
C9 - JavaScript the browser driver runs inside the job site's page
(plain strings, no imports from other app files).

SCAN_FIELDS   every visible form field -> label, kind, required, options, value
READ_VALUES   current value of fields found by an earlier scan
FIND_BUTTONS  visible buttons and links -> text (to find Apply / Next / Submit)
PAGE_ERRORS   error messages the site shows ("This field is required")
LOGIN_FORM    password fields and the username box next to them
CAPTCHA_SRCS  addresses of visible frames (to spot a CAPTCHA)

Each field found is marked with a data-irish-id attribute so the driver
can find it again to fill it in.
"""

_HELPERS = r"""
const clean = (t) => (t || '').replace(/\s+/g, ' ').trim();
const txt = (el) => (el ? clean(el.innerText || el.textContent || '') : '');
const visible = (el) => {
  if (!el || !el.getBoundingClientRect) return false;
  const r = el.getBoundingClientRect();
  if (r.width <= 1 || r.height <= 1) return false;
  const s = getComputedStyle(el);
  return s.visibility !== 'hidden' && s.display !== 'none';
};
const hiddenByAncestor = (el) => !!el.closest('[aria-hidden="true"], [hidden], header, nav, footer, [role="search"]');
const byIds = (ids) => clean((ids || '').split(/\s+/).map((id) => txt(document.getElementById(id))).join(' '));
const ownLabel = (el) => {
  if (el.getAttribute('aria-labelledby')) {
    const t = byIds(el.getAttribute('aria-labelledby'));
    if (t) return t;
  }
  if (el.id) {
    const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
    if (l && txt(l)) return txt(l);
  }
  const wrap = el.closest('label');
  if (wrap && txt(wrap)) return txt(wrap);
  if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
  return '';
};
const CONTAINER = '[data-automation-id^="formField"], .field, .form-group, .form-field, .application-question, ' +
  '.question, .input-wrapper, .application-field, li, td, fieldset, [role="group"]';
const containerLabel = (el) => {
  const box = el.closest(CONTAINER);
  if (!box) return '';
  const l = box.querySelector('legend, label, .application-label, [data-automation-id="formLabel"], .label, .question-label');
  if (l && !l.contains(el) && txt(l)) return txt(l);
  return '';
};
const labelOf = (el) => ownLabel(el) || containerLabel(el) ||
  clean(el.getAttribute('placeholder') || el.getAttribute('title') || el.getAttribute('name') || el.id || '');
const groupLabel = (el) => {
  const group = el.closest('fieldset, [role="radiogroup"], [role="group"]');
  if (group) {
    if (group.getAttribute('aria-labelledby')) { const t = byIds(group.getAttribute('aria-labelledby')); if (t) return t; }
    if (group.getAttribute('aria-label')) return clean(group.getAttribute('aria-label'));
    const lg = group.querySelector('legend');
    if (lg && txt(lg)) return txt(lg);
  }
  const box = el.closest(CONTAINER.replace(', li', '').replace(', td', ''));
  if (box) {
    const labels = [...box.querySelectorAll('legend, label, .application-label, [data-automation-id="formLabel"], .label')]
      .filter((l) => !l.querySelector('input') && !(l.htmlFor && document.getElementById(l.htmlFor) && document.getElementById(l.htmlFor).type === 'radio'));
    if (labels.length && txt(labels[0])) return txt(labels[0]);
  }
  return '';
};
const optionLabel = (r) => ownLabel(r) || clean(r.value);
const PLACEHOLDER = /^(select( one)?|choose( one)?|please select|--+.*|none selected)$/i;
const valueOf = (el) => {
  const tag = el.tagName.toLowerCase();
  const type = (el.getAttribute('type') || '').toLowerCase();
  if (tag === 'select') {
    const o = el.options[el.selectedIndex];
    return o && o.value !== '' && !PLACEHOLDER.test(clean(o.text)) ? clean(o.text) : '';
  }
  if (tag === 'button') { const t = txt(el); return PLACEHOLDER.test(t) ? '' : t; }
  if (type === 'radio') {
    const id = el.getAttribute('data-irish-id');
    const group = id ? [...document.querySelectorAll('[data-irish-id="' + id + '"]')] : [el];
    const on = group.find((r) => r.checked);
    return on ? optionLabel(on) : '';
  }
  if (type === 'checkbox') return el.checked ? 'Yes' : '';
  if (type === 'file') {
    if (el.files && el.files.length) return el.files[0].name;
    const box = el.closest('[data-automation-id^="formField"], .field, .form-group, .file-upload, div');
    const done = box && box.querySelector('[data-automation-id="file-upload-item"], [data-automation-id*="fileName"], ' +
      '[data-automation-id="file-upload-successful"], .filename, .file-name, [class*="filename"], [class*="file-name"]');
    return done ? txt(done) : '';
  }
  return clean(el.value);
};
"""

SCAN_FIELDS = "(prefix) => {" + _HELPERS + r"""
  const heads = [...document.querySelectorAll('h1, h2, h3, [role="heading"]')].filter((h) => {
    if (!visible(h) || !txt(h) || h.closest('nav, footer, [role="listbox"]')) return false;
    if (h.getAttribute('role') === 'heading' && h.tagName.toLowerCase().indexOf('h') !== 0) {
      return Number(h.getAttribute('aria-level') || 2) <= 3;
    }
    return true;
  });
  const sectionOf = (el) => {
    let found = '';
    for (const h of heads) {
      if (h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) found = txt(h);
    }
    return found.slice(0, 90);
  };
  const choiceShown = (el) => visible(el) || (el.labels && [...el.labels].some(visible)) || visible(el.parentElement);
  const fileShown = (el) => {
    let p = el;
    for (let i = 0; i < 5 && p; i++) { if (visible(p)) return true; p = p.parentElement; }
    return false;
  };
  const out = [];
  const seenGroups = new Set();
  let n = 0;
  const els = document.querySelectorAll('input, select, textarea, button[aria-haspopup="listbox"]');
  for (const el of els) {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || 'text').toLowerCase();
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    if (tag === 'input' && ['hidden', 'submit', 'button', 'image', 'reset', 'search', 'password'].includes(type)) continue;
    if (tag !== 'button' && tag !== 'select' && el.readOnly) continue;
    if (hiddenByAncestor(el)) continue;
    let kind;
    if (tag === 'select') kind = 'select';
    else if (tag === 'textarea') kind = 'textarea';
    else if (tag === 'button') kind = 'listbox';
    else if (type === 'file') kind = 'file';
    else if (type === 'radio') kind = 'radio';
    else if (type === 'checkbox') kind = 'checkbox';
    else if (el.getAttribute('role') === 'combobox' || el.closest('[data-automation-id="multiselectInputContainer"]')) kind = 'combo';
    else if (['email', 'tel', 'url', 'number', 'date'].includes(type)) kind = type;
    else kind = 'text';

    if (kind === 'file') { if (!fileShown(el)) continue; }
    else if (kind === 'radio' || kind === 'checkbox') { if (!choiceShown(el)) continue; }
    else if (!visible(el)) continue;

    const id = prefix + (n++);
    let rawLabel = '';
    let options = null;
    if (kind === 'radio') {
      const groupKey = el.name || (el.closest('fieldset, [role="radiogroup"]') || el).outerHTML.slice(0, 80);
      if (seenGroups.has(groupKey)) { n--; continue; }
      seenGroups.add(groupKey);
      const group = el.name
        ? [...document.querySelectorAll('input[type="radio"][name="' + CSS.escape(el.name) + '"]')]
        : [el];
      options = [];
      group.forEach((r, i) => {
        r.setAttribute('data-irish-id', id);
        r.setAttribute('data-irish-opt', String(i));
        options.push(optionLabel(r));
      });
      rawLabel = groupLabel(el) || labelOf(el);
    } else {
      el.setAttribute('data-irish-id', id);
      if (kind === 'checkbox') {
        const own = ownLabel(el) || labelOf(el);
        const group = el.closest('fieldset, [role="group"]');
        const many = group && group.querySelectorAll('input[type="checkbox"]').length > 1;
        const legend = many ? groupLabel(el) : '';
        rawLabel = legend && legend !== own ? legend + ': ' + own : own;
      } else {
        rawLabel = labelOf(el);
        const aid = el.getAttribute('data-automation-id') || '';
        const datePart = aid.match(/dateSection(Month|Day|Year)/);
        if (datePart) rawLabel = (containerLabel(el) || rawLabel) + ' (' + datePart[1] + ')';
      }
      if (kind === 'select') {
        options = [...el.options].filter((o) => o.value !== '' && !PLACEHOLDER.test(clean(o.text))).map((o) => clean(o.text));
      }
    }
    const wrapperText = (el.closest(CONTAINER) && el.closest(CONTAINER).querySelector('label, legend')) ?
      txt(el.closest(CONTAINER).querySelector('label, legend')) : '';
    const required = !!(el.required || el.getAttribute('aria-required') === 'true' || /\*/.test(rawLabel) ||
      /\*\s*$/.test(wrapperText) || /\brequired\b/i.test(el.getAttribute('aria-label') || '') ||
      (el.closest(CONTAINER) && el.closest(CONTAINER).querySelector('[data-automation-id="requiredIndicator"], abbr[title="required"], .required, .asterisk')));
    out.push({
      id,
      kind,
      label: clean(rawLabel).slice(0, 300),
      required,
      options,
      value: valueOf(el),
      section: sectionOf(el),
      name: el.getAttribute('name') || '',
      autocomplete: el.getAttribute('autocomplete') || '',
      automation_id: el.getAttribute('data-automation-id') || '',
      accept: el.getAttribute('accept') || '',
    });
  }
  return out;
}"""

READ_VALUES = "(ids) => {" + _HELPERS + r"""
  const out = {};
  for (const id of ids) {
    const el = document.querySelector('[data-irish-id="' + id + '"]');
    out[id] = el ? valueOf(el) : null;
  }
  return out;
}"""

FIND_BUTTONS = "(prefix) => {" + _HELPERS + r"""
  const out = [];
  const seen = new Set();
  let n = 0;
  const els = document.querySelectorAll('button, input[type="submit"], input[type="button"], a, [role="button"], [role="link"]');
  for (const el of els) {
    if (seen.has(el) || !visible(el)) continue;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    if (el.getAttribute('aria-haspopup') === 'listbox') continue;
    seen.add(el);
    const text = clean(txt(el) || el.value || el.getAttribute('aria-label') || el.getAttribute('title') || '');
    if (!text || text.length > 60) continue;
    const id = prefix + (n++);
    el.setAttribute('data-irish-btn', id);
    out.push({
      id,
      text,
      tag: el.tagName.toLowerCase(),
      type: (el.getAttribute('type') || '').toLowerCase(),
      automation_id: el.getAttribute('data-automation-id') || '',
      href: el.getAttribute('href') || '',
    });
  }
  return out;
}"""

PAGE_ERRORS = "() => {" + _HELPERS + r"""
  const sel = '[role="alert"], [data-automation-id="errorMessage"], [data-automation-id="inputAlert"], ' +
    '.error-message, .field-error, .error-text, .invalid-feedback, .error, [aria-live="assertive"]';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    const t = txt(el);
    if (t && t.length < 300 && visible(el) && !out.includes(t)) out.push(t);
  }
  return out.slice(0, 8);
}"""

LOGIN_FORM = "() => {" + _HELPERS + r"""
  const pw = [...document.querySelectorAll('input[type="password"]')].filter(visible);
  if (!pw.length) return { passwords: 0 };
  pw.forEach((p, i) => p.setAttribute('data-irish-login', 'pw' + i));
  const form = pw[0].closest('form') || document;
  const users = [...form.querySelectorAll('input[type="email"], input[type="text"], input:not([type])')].filter(visible);
  const user = users.find((u) => /mail|user|login|account/i.test(
      (u.getAttribute('name') || '') + ' ' + (u.getAttribute('autocomplete') || '') + ' ' +
      (u.getAttribute('data-automation-id') || '') + ' ' + labelOf(u))) || users[0];
  if (user) user.setAttribute('data-irish-login', 'user');
  return { passwords: pw.length, user: !!user };
}"""

CAPTCHA_SRCS = "() => {" + _HELPERS + r"""
  return [...document.querySelectorAll('iframe')].filter(visible).map((f) => f.getAttribute('src') || '');
}"""

LISTBOX_OPTIONS = "() => {" + _HELPERS + r"""
  const boxes = [...document.querySelectorAll('[role="listbox"]')].filter(visible);
  const box = boxes[boxes.length - 1];
  if (!box) return [];
  return [...box.querySelectorAll('[role="option"]')].map((o) => txt(o)).filter((t) => t && !PLACEHOLDER.test(t));
}"""
