"""
Delete resumes from Google Cloud Storage (optional, set GCS_BUCKET in .env).

Same argument as local_delete: "all" deletes every resume, a file name
deletes only that one. Deleting from history/ in the app also deletes the
cloud copy when GCS_BUCKET is set.

CLI:
    python -m configuration.google_cloud_delete all
    python -m configuration.google_cloud_delete Company/my_resume.pdf
"""
from __future__ import annotations

import logging
import sys

from configuration.google_cloud_upload import PREFIX, bucket
from configuration.settings import settings

log = logging.getLogger("irish.cloud")


def delete_cloud_resume(target: str) -> list[str]:
    deleted: list[str] = []
    for blob in bucket().list_blobs(prefix=PREFIX):
        name = blob.name.removeprefix(PREFIX)
        if target.strip().lower() == "all" or name == target or name.endswith("/" + target):
            blob.delete()
            deleted.append(name)
    return deleted


def delete_if_enabled(target: str) -> dict:
    """Delete the cloud copies too when GCS_BUCKET is set. Never raises."""
    if not settings.gcs_bucket:
        return {"cloud_deleted": None}
    try:
        return {"cloud_deleted": delete_cloud_resume(target)}
    except Exception as exc:  # noqa: BLE001 - the local delete already worked
        log.warning("Google Cloud delete failed: %s", exc)
        return {"cloud_deleted": None, "cloud_error": str(exc)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    removed = delete_cloud_resume(sys.argv[1])
    print("\n".join(removed) if removed else "Nothing deleted.")
