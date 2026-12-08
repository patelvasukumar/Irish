"""
C7 - Read-only Gmail access through the Gmail API (the mailbox named in the proposal).

The user signs in once with Google (python -m scripts.setup_gmail) and allows
ONLY the scope gmail.readonly: Irish can read emails, but it can never send,
change, label or delete anything. The sign-in token is kept in a git-ignored
file in configuration/ and refreshed by itself.

Each new email is fetched as raw RFC 822 bytes, so the tracker reads it with
exactly the same code as an email from the IMAP mailbox (mailbox.py).
Only the subject, sender, time and a link are saved - never the body (R9).
"""
from __future__ import annotations

import base64
import logging
from pathlib import Path

from configuration.settings import settings

log = logging.getLogger("irish.gmail")

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]  # read-only, nothing else

SETUP_HELP = (
    "Gmail API is not set up. 1) In Google Cloud Console create an OAuth client ID (Desktop app) for the "
    "Gmail API and save its JSON as configuration/gmail_credentials.json. 2) Run:  python -m scripts.setup_gmail"
)


def is_configured() -> bool:
    """True once the user has signed in with Google (the token file exists)."""
    return Path(settings.gmail_token_file).is_file()


def _credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token = Path(settings.gmail_token_file)
    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token.write_text(creds.to_json(), encoding="utf-8")
        else:
            raise RuntimeError("The Gmail sign-in has expired. Run  python -m scripts.setup_gmail  again.")
    return creds


def _service():
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:  # pragma: no cover - listed in requirements.txt
        raise RuntimeError("Install the Gmail API client:  pip install -r requirements.txt") from exc
    return build("gmail", "v1", credentials=_credentials(), cache_discovery=False)


def web_link(gmail_id: str) -> str:
    """Opens the email in Gmail on the web."""
    return f"https://mail.google.com/mail/u/0/#all/{gmail_id}"


def raw_messages(days: int = 14, limit: int = 100) -> list[tuple[str, bytes]]:
    """(Gmail id, raw email bytes) of the newest emails from the last `days` days, oldest first."""
    service = _service()
    ids: list[str] = []
    page_token = None
    while len(ids) < limit:
        resp = service.users().messages().list(
            # Received mail only, like the IMAP inbox: the user's own sent emails (for example the
            # follow-up Irish drafted) and drafts must not change a job's status.
            userId="me", q=f"newer_than:{int(days)}d -in:sent -in:drafts -in:chats",
            maxResults=min(100, limit - len(ids)), pageToken=page_token,
        ).execute()
        ids += [m["id"] for m in resp.get("messages", [])]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    out: list[tuple[str, bytes]] = []
    for gmail_id in reversed(ids[:limit]):  # Gmail lists newest first; process oldest first like IMAP
        msg = service.users().messages().get(userId="me", id=gmail_id, format="raw").execute()
        out.append((gmail_id, base64.urlsafe_b64decode(msg["raw"].encode())))
    return out


def sign_in(credentials_file: Path | None = None, token_file: Path | None = None) -> str:
    """One-time Google sign-in in the browser (read-only scope). Returns the Gmail address."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    credentials_file = Path(credentials_file or settings.gmail_credentials_file)
    token_file = Path(token_file or settings.gmail_token_file)
    if not credentials_file.is_file():
        raise FileNotFoundError(SETUP_HELP)
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(creds.to_json(), encoding="utf-8")
    profile = build("gmail", "v1", credentials=creds, cache_discovery=False).users().getProfile(userId="me").execute()
    return profile.get("emailAddress", "")
