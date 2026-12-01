# Bug report (1 Dec 2026): Workday job links fail with "HTTP 429"

**Reported by:** Kavya Vasani
**Assigned to:** Harpreet
**Code tested:** `origin/vasupatel` at `86363a4` on Windows, with the backend running locally
**Priority:** medium. Many large employers post on Workday (`*.myworkdayjobs.com`), so a lot of real links will fail.

## Steps to reproduce

1. Start the backend and the web app.
2. On the Tailor screen, step 2 **Job posting**, choose the **Link** tab.
3. Paste:
   `https://mitel.wd3.myworkdayjobs.com/mitelcareers/job/Ottawa/Junior-Full-Stack-Web-Developer_R013211?source=LinkedIn`
4. Click **Read posting**.

**Expected:** the posting is read: title "Junior Full Stack Web Developer", company Mitel, city Ottawa.
**Actual:** a red error: "The job site returned HTTP 429."

## What I found

- `fetch_posting()` in `backend/text_recognition/dependent/posting_reader.py` got **429 on every try**, both with and without `?source=LinkedIn`. Adding a browser-style `Accept` header did not help reliably.
- A plain `curl` of the same page returned **200**, and the page has JSON-LD job data. So the posting is public: Workday's bot protection is blocking the app's HTTP client specifically.
- Workday also has a public JSON link for each posting, which returned 200 with `jobPostingInfo.title` and `jobPostingInfo.jobDescription`:
  `https://mitel.wd3.myworkdayjobs.com/wday/cxs/mitel/mitelcareers/job/Ottawa/Junior-Full-Stack-Web-Developer_R013211`
  The pattern is `https://<tenant>.<wdN>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/job/<rest of the path>`.

## Two problems

### 1. The error message is unclear

"The job site returned HTTP 429." doesn't tell the user what to do. A 429 (and also 503 from bot protection) should be handled like 401/403:

```python
if response.status_code in (401, 403, 429, 503):
    raise PostingFetchError(
        "The job site blocked the request. Paste the text or upload a screenshot."
    )
```

### 2. Workday links should be read from Workday's JSON link

In `fetch_posting()`, before the normal HTML request, detect `myworkdayjobs.com`, build the `/wday/cxs/...` URL, and use `jobPostingInfo`:

```python
_WORKDAY = re.compile(r"^https://(?P<host>(?P<tenant>[\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?(?P<site>[^/]+)/(?P<path>job/.+?)(?:\?.*)?$")

m = _WORKDAY.match(url)
if m:
    api = f"https://{m['host']}/wday/cxs/{m['tenant']}/{m['site']}/{m['path']}"
    info = client.get(api, headers={"Accept": "application/json"}).json()["jobPostingInfo"]
    text = f"{info['title']}\n{info.get('location', '')}\n\n" + BeautifulSoup(info["jobDescription"], "html.parser").get_text("\n")
    return {"url": url, "text": normalize_text(text), "source": "workday"}
```

Keep `_check_public_url()` before this, and fall back to the normal HTML path if the JSON request fails. The company name is not in `jobPostingInfo` under a fixed key. Use `hiringOrganization.name` from the page's JSON-LD if you can get it, or the tenant name (`mitel`) with the first letter capitalised.

## Tests to add

- A unit test for the URL rewrite (no network): the Mitel link above becomes the `/wday/cxs/mitel/mitelcareers/job/Ottawa/...` link, with the `?source=LinkedIn` part removed.
- A unit test that a 429 response gives the "blocked, paste the text" message. Use `httpx.MockTransport` or monkeypatch.

## Workaround until it's fixed

Open the posting in a browser, copy the text, and use the **Text** tab, or take a screenshot and use the **Screenshot** tab. Both work for Workday postings.
