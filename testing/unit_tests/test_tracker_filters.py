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
