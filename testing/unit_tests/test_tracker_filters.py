"""Tracker panel filters (C6/C7): each province, city and company appears once.

Bug found in the part 2 requirements audit (3 Dec 2026): a job saved with
province "ON" showed a separate "ON" filter next to "Ontario". The profile
form already stored full names (bug 12); tracker jobs did not.
"""
from fastapi.testclient import TestClient

from backend.job_tracker.independent.filters import filter_jobs, filter_options
from backend.main import app

client = TestClient(app)


def _job(**kw):
    return {"title": "Dev", "status": "Applied", "applied_at": "2026-12-01T10:00:00+00:00", **kw}


# ---- pure filter functions (jobs saved before the fix may still hold "ON") -------------
def test_filter_options_show_each_place_once():
    jobs = [
        _job(company="Shopify", city="Ottawa", province="ON"),
        _job(company="shopify ", city="ottawa", province="Ontario"),
        _job(company="Mitel", city="Kanata", province="on"),
        _job(company="BC Hydro", city="Vancouver", province="BC"),
    ]
    opts = filter_options(jobs)
    assert opts["provinces"] == ["British Columbia", "Ontario"]
    assert opts["cities"] == ["Kanata", "Ottawa", "Vancouver"]
    assert opts["companies"] == ["BC Hydro", "Mitel", "Shopify"]


def test_province_filter_matches_short_and_full_names():
    jobs = [_job(id="a", province="ON"), _job(id="b", province="Ontario"), _job(id="c", province="Quebec")]
    assert {j["id"] for j in filter_jobs(jobs, province="Ontario")} == {"a", "b"}
    assert {j["id"] for j in filter_jobs(jobs, province="ON")} == {"a", "b"}
    assert {j["id"] for j in filter_jobs(jobs, province="QC")} == {"c"}


def test_city_and_company_filters_ignore_case_and_spaces():
    jobs = [_job(id="a", city="Ottawa", company="Shopify"), _job(id="b", city="ottawa ", company="SHOPIFY")]
    assert {j["id"] for j in filter_jobs(jobs, city="OTTAWA")} == {"a", "b"}
    assert {j["id"] for j in filter_jobs(jobs, company="shopify")} == {"a", "b"}


# ---- through the API, the way the Tracker screen uses it --------------------------------
def test_jobs_are_saved_with_the_full_province_name():
    a = client.post("/api/tracker/jobs", json={"title": "Prov A", "company": "ProvCo", "city": "Kingston", "province": "ON"}).json()
    b = client.post("/api/tracker/jobs", json={"title": "Prov B", "company": "ProvCo", "city": "Kingston", "province": "Ontario"}).json()
    assert a["province"] == "Ontario" and b["province"] == "Ontario"

    provinces = client.get("/api/tracker/jobs").json()["filters"]["provinces"]
    assert "ON" not in provinces and provinces.count("Ontario") == 1

    # Editing the province by hand is stored the same way
    edited = client.patch(f"/api/tracker/jobs/{a['id']}", json={"province": "qc"}).json()
    assert edited["province"] == "Quebec"
    ids = [j["id"] for j in client.get("/api/tracker/jobs", params={"province": "QC"}).json()["jobs"]]
    assert a["id"] in ids and b["id"] not in ids


# ---- status summary row (counts over all jobs, also when a filter is on) ----------------
def test_status_counts_cover_all_jobs():
    from backend.job_tracker.independent.filters import status_counts

    assert status_counts([_job(status="Applied"), _job(status="Applied"), _job(status="Rejected"), _job(status="?")]) == {
        "Applied": 2, "Interview in progress": 0, "Rejected": 1, "Successful": 0,
    }
    a = client.post("/api/tracker/jobs", json={"title": "Count A", "company": "CountCo"}).json()
    client.patch(f"/api/tracker/jobs/{a['id']}", json={"status": "Rejected"})
    all_counts = client.get("/api/tracker/jobs").json()["status_counts"]
    filtered = client.get("/api/tracker/jobs", params={"status": "Applied"}).json()
    assert filtered["status_counts"] == all_counts and all_counts["Rejected"] >= 1
    assert all(j["status"] == "Applied" for j in filtered["jobs"])


# ---- 8 Dec 2026: provinces written short, accented cities, blank names ---------------------
def test_short_province_names_are_one_province():
    from backend.text_recognition.independent.skill_extractor import normalize_province

    for v in ("ON", "Ont.", "ont", "Ontario"):
        assert normalize_province(v) == "Ontario"
    for v in ("QC", "Qué.", "Québec", "PQ"):
        assert normalize_province(v) == "Quebec"
    assert normalize_province("B.C.") == "British Columbia" and normalize_province("P.E.I.") == "Prince Edward Island"
    assert normalize_province("Colombie-Britannique") == "British Columbia"
    assert normalize_province("Texas") == "Texas"


def test_accented_and_plain_city_names_filter_together():
    jobs = [{"title": "A", "city": "Montréal", "applied_at": "2026-12-01T00:00:00+00:00"},
            {"title": "B", "city": "Montreal", "applied_at": "2026-12-02T00:00:00+00:00"},
            {"title": "Développeur", "city": "Ottawa", "applied_at": "2026-12-03T00:00:00+00:00"}]
    assert [j["title"] for j in filter_jobs(jobs, city="Montreal")] == ["B", "A"]
    assert [j["title"] for j in filter_jobs(jobs, city="montréal")] == ["B", "A"]
    assert filter_options(jobs)["cities"] == ["Montreal", "Ottawa"]
    assert [j["title"] for j in filter_jobs(jobs, search="developpeur")] == ["Développeur"]


def test_posting_city_comes_from_the_location_line_and_ignores_accents():
    from backend.text_recognition.independent.skill_extractor import extract_location

    assert extract_location("Location: Kanata, ON\nWe also have offices in Toronto.")["city"] == "Kanata"
    assert extract_location("Développeur — Montréal, QC") == {"city": "Montreal", "province": "Quebec"}
    assert extract_location("Hybrid in Orléans, Ontario")["city"] == "Orleans"
    assert extract_location("Ottawa-based team")["city"] == "Ottawa"


def test_blank_title_and_company_are_cleaned():
    job = client.post("/api/tracker/jobs", json={"title": "   ", "company": "  ", "city": " Ottawa "}).json()
    assert job["title"] == "Untitled role" and job["company"] is None and job["city"] == "Ottawa"
    job = client.patch(f"/api/tracker/jobs/{job['id']}", json={"title": "  ", "province": "Ont."}).json()
    assert job["title"] == "Untitled role" and job["province"] == "Ontario"
