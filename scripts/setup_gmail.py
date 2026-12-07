"""
Sign in to Gmail once for the job tracker agent (C7) - read-only.

    python -m scripts.setup_gmail

Before you run it:
  1. Google Cloud Console -> APIs & Services -> enable the Gmail API.
  2. OAuth consent screen: External, add your Gmail address as a test user.
  3. Credentials -> Create credentials -> OAuth client ID -> Desktop app -> Download JSON.
  4. Save that file as  configuration/gmail_credentials.json  (git-ignored, never committed).

A browser window opens: sign in and allow "View your email messages and settings"
(gmail.readonly). Irish can then read emails, but never send, change or delete one.
The token is saved in configuration/.gmail_token.json (git-ignored). To stop it,
delete that file, or remove Irish at https://myaccount.google.com/permissions.
"""
from __future__ import annotations

import sys

from backend.job_tracker.dependent.gmail_api import SETUP_HELP, sign_in
from configuration.settings import settings


def main() -> int:
    if not settings.gmail_credentials_file.is_file():
        print(SETUP_HELP)
        print(f"\nExpected the OAuth client file at: {settings.gmail_credentials_file}")
        return 1
    print("A browser window opens - sign in and allow read-only access to Gmail...")
    address = sign_in()
    print(f"Done. Irish can now read {address or 'your Gmail'} (read-only).")
    print(f"Token saved in {settings.gmail_token_file} (git-ignored).")
    print("Restart the backend. GET /api/health shows: mailbox = connected (Gmail API, read-only).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
