"""Test setup: isolated temp data folder and the offline stub LLM."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="irish_test_"))
os.environ.update({
    "LLM_PROVIDER": "stub",
    "LOCAL_STORE_FILE": str(_TMP / "store.json"),
    "HISTORY_DIR": str(_TMP / "history"),
    "CREDENTIAL_KEY_FILE": str(_TMP / "cred.key"),
    "NEO4J_URI": "",
    "DATABASE_URL": "",
    "EMBEDDINGS_ENABLED": "false",  # test_semantic.py turns it on with a fake model
    # Apply agent: an invisible browser with its own profile, closed as soon as a test ends
    "APPLY_BROWSER_HEADLESS": "true",
    "APPLY_BROWSER_CHANNEL": "auto",
    "APPLY_BROWSER_PROFILE_DIR": str(_TMP / "browser_profile"),
    "APPLY_KEEP_OPEN_MINUTES": "0",
    "APPLY_WAIT_MINUTES": "2",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # Irish/
