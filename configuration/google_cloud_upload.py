"""
Upload a saved resume to Google Cloud Storage (optional, set GCS_BUCKET in .env).

Every resume and cover letter saved into history/ is also copied to
gs://<GCS_BUCKET>/resumes/<company>/<file> when GCS_BUCKET is set. The local
file is always kept; a cloud error never stops the local save.

Sign-in: GCS_CREDENTIALS_FILE (a service-account key .json kept OUTSIDE this
repository) or the default Google Cloud login (`gcloud auth application-default login`).

CLI:  python -m configuration.google_cloud_upload history/Company/my_resume.pdf
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from configuration.settings import settings

log = logging.getLogger("irish.cloud")
PREFIX = "resumes/"


def bucket():
    """The Google Cloud Storage bucket from the settings."""
    if not settings.gcs_bucket:
        raise RuntimeError("GCS_BUCKET is not set in .env - Google Cloud storage is disabled.")
    try:
        from google.cloud import storage
    except ImportError as exc:
        raise RuntimeError("Install google-cloud-storage to use Google Cloud storage.") from exc
    if settings.gcs_credentials_file:
        client = storage.Client.from_service_account_json(settings.gcs_credentials_file)
    else:
        client = storage.Client()
    return client.bucket(settings.gcs_bucket)


def upload_resume(local_path: str | Path) -> str:
    path = Path(local_path).resolve()
    rel = path.relative_to(settings.history_dir.resolve()).as_posix()
    bucket().blob(f"{PREFIX}{rel}").upload_from_filename(str(path))
    return f"gs://{settings.gcs_bucket}/{PREFIX}{rel}"


def upload_if_enabled(local_path: str | Path) -> dict:
    """Copy a saved file to the cloud when GCS_BUCKET is set. Never raises."""
    if not settings.gcs_bucket:
        return {"cloud": None}
    try:
        return {"cloud": upload_resume(local_path)}
    except Exception as exc:  # noqa: BLE001 - the local save already worked
        log.warning("Google Cloud upload failed: %s", exc)
        return {"cloud": None, "cloud_error": str(exc)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    print(upload_resume(sys.argv[1]))
