"""C7 - job tracker agent: email to job matching, HTML emails, links and the mailbox check."""
from email.message import EmailMessage

from fastapi.testclient import TestClient

from backend.job_tracker.dependent import mailbox
from backend.job_tracker.independent.email_classifier import (
    email_link,
    guess_company_from_sender,
    same_company,
    title_from_subject,
)
from backend.main import app

client = TestClient(app)


# ---- pure rules -----------------------------------------------------------------
def test_company_from_ats_and_personal_senders():
    assert guess_company_from_sender("Birch Labs @ Workday <birchlabs@myworkday.com>") == "Birch Labs"
    assert guess_company_from_sender("Workday <birchlabs@myworkday.com>") == "Birchlabs"
    assert guess_company_from_sender("no-reply@myworkday.com") is None
    assert guess_company_from_sender("Jane Smith <jane.smith@gmail.com>") is None  # a person, not a company
    assert guess_company_from_sender("talent@acme.com") == "Acme"


def test_company_names_compare_loosely():
    assert same_company("Birch Labs Inc.", "birch-labs")
    assert same_company("Birch", "Birch Labs Canada")
    assert not same_company("Bir", "Birch Labs")
    assert not same_company(None, "Birch")


def test_job_title_from_subject():
    assert title_from_subject("Thank you for applying to Junior Developer at Birch Labs") == "Junior Developer"
    assert title_from_subject("Your application for the Data Analyst position") == "Data Analyst"
    assert title_from_subject("Interview invitation - QA Analyst (JR-10423)") == "QA Analyst"
    assert title_from_subject("Application for Backend Developer, Req #12345 at Shopify") == "Backend Developer"
    assert title_from_subject("Thank you for your application") is None


def test_gmail_link_opens_the_email():
    assert email_link("imap.gmail.com", "<abc+1@mail.gmail.com>") == \
        "https://mail.google.com/mail/u/0/#search/rfc822msgid%3Aabc%2B1%40mail.gmail.com"
    assert email_link("imap.example.ca", "<x@y>") is None and email_link("imap.gmail.com", None) is None


# ---- matching emails to jobs ------------------------------------------------------
def _job(title, company, applied_at, status="Applied"):
    return client.post("/api/tracker/jobs", json={
        "title": title, "company": company, "applied_at": applied_at, "status": status}).json()


def test_email_goes_to_the_job_with_the_same_title():
    dev = _job("Junior Developer", "Birch Labs Inc.", "2026-11-01T10:00:00+00:00")
    qa = _job("QA Analyst", "Birch Labs Inc.", "2026-11-20T10:00:00+00:00")
    r = client.post("/api/tracker/emails", json={
        "subject": "Interview invitation - Junior Developer",
        "sender": "Birch Labs @ Workday <birchlabs@myworkday.com>"}).json()
    assert r["job_id"] == dev["id"] and r["status_changed"] is True
    assert client.get(f"/api/tracker/jobs/{qa['id']}").json()["status"] == "Applied"


def test_email_without_a_title_goes_to_the_newest_open_application():
    old = _job("Data Analyst", "Cedar Health", "2026-10-01T10:00:00+00:00", status="Rejected")
    new = _job("Data Engineer", "Cedar Health", "2026-11-15T10:00:00+00:00")
    r = client.post("/api/tracker/emails", json={
        "subject": "Next steps", "sender": "Cedar Health Talent <talent@cedarhealth.ca>",
        "snippet": "We would like to schedule a call about your application."}).json()
    assert r["job_id"] == new["id"] and r["job_id"] != old["id"]


def test_unknown_job_is_added_with_its_real_title():
    r = client.post("/api/tracker/emails", json={
        "subject": "Thank you for applying to Cloud Engineer at Spruce Systems",
        "sender": "Spruce Systems Careers <careers@sprucesystems.ca>"}).json()
    assert r["job_created"] is True
    job = client.get(f"/api/tracker/jobs/{r['job_id']}").json()
    assert job["title"] == "Cloud Engineer" and job["company"] == "Spruce Systems" and job["source"] == "email"


# ---- reading the mailbox ------------------------------------------------------------
def _html_email(subject, sender, html, message_id):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["Message-ID"] = subject, sender, message_id
    msg["Date"] = "Mon, 30 Nov 2026 09:00:00 -0500"
    msg.set_content(html, subtype="html")
    return msg


def test_html_only_email_is_read_as_text():
    msg = _html_email("Update", "x@y.ca", "<html><head><style>p{}</style></head><body><p>We regret to "
                      "inform you</p><p>that the role is filled.</p></body></html>", "<1@y>")
    assert mailbox._snippet(msg) == "We regret to inform you that the role is filled."


class FakeImap:
    """Stands in for imaplib.IMAP4_SSL: one HTML-only Workday rejection email."""
    messages = []

    def __init__(self, host):
        self.selected_readonly = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        return "OK", []

    def select(self, folder, readonly=False):
        assert readonly is True  # never changes the mailbox
        return "OK", []

    def search(self, charset, query):
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.messages)))]

    def fetch(self, num, what):
        assert "PEEK" in what  # reading does not mark the email as read
        return "OK", [(b"1", self.messages[int(num) - 1].as_bytes())]


def test_mailbox_check_updates_the_status_and_saves_a_link(monkeypatch):
    job = _job("Mobile Developer", "Willow Apps", "2026-11-25T10:00:00+00:00")
    FakeImap.messages = [_html_email(
        "Your application for Mobile Developer", "Willow Apps @ Workday <willowapps@myworkday.com>",
        "<p>Unfortunately we will not be moving forward with your application.</p>", "<wd-77@myworkday.com>")]
    monkeypatch.setattr(mailbox.imaplib, "IMAP4_SSL", FakeImap)
    monkeypatch.setattr(mailbox, "is_configured", lambda: True)

    out = client.post("/api/tracker/check-mailbox").json()
    assert out["checked"] == 1 and out["job_emails"] == 1
    detail = client.get(f"/api/tracker/jobs/{job['id']}").json()
    assert detail["status"] == "Rejected"
    assert detail["emails"][0]["link"].startswith("https://mail.google.com/")
    assert "snippet" not in detail["emails"][0]  # the body is never saved (R9)

    again = client.post("/api/tracker/check-mailbox").json()  # same email again: skipped
    assert again["job_emails"] == 0
    state = client.get("/api/tracker/state").json()["mailbox"]
    assert state["last_result"] == {"checked": 1, "job_emails": 0} and state["last_error"] is None


# ---- 8 Dec 2026: French emails, job boards, recruiter mail -----------------------------------
def test_french_emails_from_quebec_employers_are_sorted():
    from backend.job_tracker.independent.email_classifier import classify_email

    def status(subject, sender, snippet):
        r = classify_email(subject, sender, snippet)
        return r["status"].value if r["is_job"] and r["status"] else None

    assert status("Mise à jour de votre candidature", "Desjardins <emplois@desjardins.com>",
                  "Nous avons le regret de vous informer que votre candidature n’a pas été retenue.") == "Rejected"
    assert status("Invitation à une entrevue", "Desjardins <emplois@desjardins.com>", "") == "Interview in progress"
    assert status("Merci d'avoir postulé", "Banque Nationale <carrieres@bnc.ca>",
                  "Nous avons bien reçu votre candidature.") == "Applied"
    assert status("Félicitations !", "Desjardins <rh@desjardins.com>",
                  "Nous avons le plaisir de vous offrir le poste de développeur.") == "Successful"
    # French job alerts and shop mail are not applications
    assert not classify_email("Nouveaux emplois pour vous", "Jobboom <alertes@jobboom.com>",
                              "Voici les offres d'emploi du jour.")["is_job"]
    assert not classify_email("Votre commande", "SAQ <info@saq.com>", "Malheureusement, elle est en retard.")["is_job"]


def test_job_board_mail_names_the_employer_not_the_board():
    sender = "LinkedIn <jobs-noreply@linkedin.com>"
    assert guess_company_from_sender(sender, "Your application was sent to Quillfeather Robotics") == "Quillfeather Robotics"
    assert guess_company_from_sender(sender, "Software Developer jobs in Ottawa") is None
    r = client.post("/api/tracker/emails", json={"subject": "Your application was sent to Quillfeather Robotics",
                                                 "sender": sender, "snippet": "Junior Developer"}).json()
    assert r["job_created"] and r["status"] == "Applied"
    job = client.get(f"/api/tracker/jobs/{r['job_id']}").json()
    assert job["company"] == "Quillfeather Robotics"


def test_unsure_email_does_not_add_a_job_without_an_ai_model():
    before = len(client.get("/api/tracker/jobs").json()["jobs"])
    r = client.post("/api/tracker/emails", json={
        "subject": "Exciting opportunity: Senior Engineer role", "sender": "Jane Recruiter <jane@talentfirm.com>",
        "snippet": "I came across your profile and think you would be a great fit."}).json()
    assert r["is_job"] is False and "no job added" in r["skipped"]
    assert len(client.get("/api/tracker/jobs").json()["jobs"]) == before


def test_only_web_links_are_kept_for_an_email():
    r = client.post("/api/tracker/emails", json={
        "subject": "Thank you for applying to Linkcheck Developer", "sender": "Linkcheck <jobs@linkcheck.ca>",
        "link": "javascript:alert(1)"}).json()
    email = client.get(f"/api/tracker/jobs/{r['job_id']}").json()["emails"][-1]
    assert email["link"] is None


def test_a_short_company_name_does_not_catch_every_email():
    one = client.post("/api/tracker/jobs", json={"title": "Analyst", "company": "B"}).json()
    r = client.post("/api/tracker/emails", json={"subject": "Thank you for applying to Birchwood Developer",
                                                 "sender": "Birchwood Careers <careers@birchwood.ca>"}).json()
    assert r["job_id"] != one["id"] and r["job_created"]
