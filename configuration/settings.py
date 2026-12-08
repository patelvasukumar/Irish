"""
Irish - central settings.

This is the ONLY place to change API links, AI model names and paths.
Values are read from environment variables / the git-ignored `.env` file
in the project root, with safe defaults so the app runs out of the box.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # optional: load .env if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # pragma: no cover
    pass

ROOT_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# Portable Tesseract kept inside the project (python -m scripts.setup_tesseract),
# so nothing has to be installed on the C: drive.
BUNDLED_TESSERACT_DIR = ROOT_DIR / "tools" / "tesseract"


def _default_tesseract_cmd() -> str:
    """TESSERACT_CMD from .env, else the copy in tools/tesseract/, else '' (tesseract on PATH)."""
    for exe in (BUNDLED_TESSERACT_DIR / "tesseract.exe", BUNDLED_TESSERACT_DIR / "tesseract"):
        if exe.is_file():
            return str(exe)
    return ""


@dataclass(frozen=True)
class Settings:
    # ---- App -------------------------------------------------------------
    app_name: str = "Irish"
    api_prefix: str = "/api"
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in _env("CORS_ORIGINS", "*").split(",") if o.strip()]
    )

    # ---- C2 Text generation (free LLMs first) ----------------------------
    # One of: ollama | groq | gemini | claude | stub
    llm_provider: str = _env("LLM_PROVIDER", "ollama").lower()
    llm_temperature: float = float(_env("LLM_TEMPERATURE", "0.3"))
    llm_timeout_seconds: float = float(_env("LLM_TIMEOUT_SECONDS", "120"))
    # Fall back to the offline stub writer if the chosen LLM is unreachable.
    llm_fallback_to_stub: bool = _env("LLM_FALLBACK_TO_STUB", "true").lower() == "true"

    # Ollama - free, runs locally (https://ollama.com). `ollama pull llama3.2`
    ollama_url: str = _env("OLLAMA_URL", "http://127.0.0.1:11434")
    ollama_model: str = _env("OLLAMA_MODEL", "llama3.2")

    # Groq - free tier, hosted (https://console.groq.com)
    groq_url: str = _env("GROQ_URL", "https://api.groq.com/openai/v1")
    groq_api_key: str = _env("GROQ_API_KEY")
    groq_model: str = _env("GROQ_MODEL", "llama-3.1-8b-instant")

    # Google Gemini - free tier, hosted (https://aistudio.google.com)
    gemini_url: str = _env("GEMINI_URL", "https://generativelanguage.googleapis.com/v1beta")
    gemini_api_key: str = _env("GEMINI_API_KEY")
    gemini_model: str = _env("GEMINI_MODEL", "gemini-2.0-flash")

    # Claude API from Anthropic - hosted, paid per use (https://docs.claude.com)
    anthropic_url: str = _env("ANTHROPIC_URL", "https://api.anthropic.com/v1")
    anthropic_api_key: str = _env("ANTHROPIC_API_KEY")
    anthropic_model: str = _env("ANTHROPIC_MODEL", "claude-haiku-5-5")
    anthropic_max_tokens: int = int(_env("ANTHROPIC_MAX_TOKENS", "4096"))

    # ---- C3 Image recognition --------------------------------------------
    # Full path to tesseract.exe. Empty = the portable copy in tools/tesseract/
    # (if it is there), otherwise tesseract on PATH.
    tesseract_cmd: str = _env("TESSERACT_CMD") or _default_tesseract_cmd()
    # Language(s) for OCR, e.g. "eng" or "eng+fra" (the .traineddata files must be in tessdata/).
    ocr_languages: str = _env("OCR_LANGUAGES", "eng")

    # ---- C4 Graph RAG (Neo4j) - empty = in-memory skill graph ---------------
    neo4j_uri: str = _env("NEO4J_URI")
    neo4j_user: str = _env("NEO4J_USER", "neo4j")
    neo4j_password: str = _env("NEO4J_PASSWORD")

    # ---- C5 Data store (PostgreSQL + pgvector) - set up later --------------
    database_url: str = _env("DATABASE_URL")
    # Until the database is ready, data is kept in a local JSON file.
    local_store_file: Path = Path(
        _env("LOCAL_STORE_FILE", str(ROOT_DIR / "data" / "irish_store.json"))
    )

    # ---- Semantic match (embeddings + pgvector) ----------------------------
    # Free local model via fastembed; downloaded once (~130 MB) on first use.
    embeddings_enabled: bool = _env("EMBEDDINGS_ENABLED", "true").lower() == "true"
    embedding_model: str = _env("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    embedding_cache_dir: Path = Path(
        _env("EMBEDDING_CACHE_DIR", str(ROOT_DIR / "data" / "embedding_model"))
    )

    # ---- Files -------------------------------------------------------------
    history_dir: Path = Path(_env("HISTORY_DIR", str(ROOT_DIR / "history")))
    upload_max_mb: int = int(_env("UPLOAD_MAX_MB", "10"))

    # ---- C8 Credential manager --------------------------------------------
    # Encryption key file - stays on the laptop, never committed.
    credential_key_file: Path = Path(
        _env("CREDENTIAL_KEY_FILE", str(ROOT_DIR / "configuration" / ".credential.key"))
    )

    # ---- C7 Job tracker mailbox (read-only): Gmail API or IMAP ---------------
    # auto = the Gmail API once you signed in (python -m scripts.setup_gmail), else IMAP | gmail_api | imap
    mailbox_provider: str = _env("MAILBOX_PROVIDER", "auto").lower()
    # Gmail API: the OAuth client file from Google Cloud Console, and the sign-in token (both git-ignored).
    # (empty in .env = the default place in configuration/)
    gmail_credentials_file: Path = Path(
        _env("GMAIL_CREDENTIALS_FILE") or str(ROOT_DIR / "configuration" / "gmail_credentials.json")
    )
    gmail_token_file: Path = Path(_env("GMAIL_TOKEN_FILE") or str(ROOT_DIR / "configuration" / ".gmail_token.json"))
    # IMAP: any mailbox with an app password
    imap_host: str = _env("IMAP_HOST", "imap.gmail.com")
    imap_user: str = _env("IMAP_USER")
    imap_password: str = _env("IMAP_PASSWORD")  # use an app password
    imap_folder: str = _env("IMAP_FOLDER", "INBOX")
    # The agent checks the mailbox by itself this often (minutes); 0 = only with the "Check mailbox" button.
    mailbox_check_minutes: int = int(_env("MAILBOX_CHECK_MINUTES", "30"))
    # How the agent sorts job emails: hybrid (rules, then the LLM when unsure) | llm | rules (no AI).
    email_classifier: str = _env("EMAIL_CLASSIFIER", "hybrid").lower()
    # At most this many emails per mailbox check are sent to the LLM (keeps a check quick).
    email_llm_max_per_check: int = int(_env("EMAIL_LLM_MAX_PER_CHECK", "20"))

    # Follow-up reminders: remind after this many days with no reply, at most this many times.
    follow_up_after_days: int = int(_env("FOLLOW_UP_AFTER_DAYS", "7"))
    follow_up_max: int = int(_env("FOLLOW_UP_MAX", "2"))

    # ---- C9 Apply agent (browser automation) -----------------------------------
    # Browser for the apply agent: auto (Chrome, then Edge, then Playwright's Chromium) | chrome | msedge | chromium
    apply_browser_channel: str = _env("APPLY_BROWSER_CHANNEL", "auto").lower()
    # false = a visible window you can watch and take over (recommended)
    apply_browser_headless: bool = _env("APPLY_BROWSER_HEADLESS", "false").lower() == "true"
    # The agent's own browser profile: remembers job-site sign-ins, never committed.
    apply_browser_profile_dir: Path = Path(
        _env("APPLY_BROWSER_PROFILE_DIR", str(ROOT_DIR / "data" / "browser_profile"))
    )
    apply_step_timeout_seconds: float = float(_env("APPLY_STEP_TIMEOUT_SECONDS", "20"))
    # How long the agent waits for your answer before it stops (minutes).
    apply_wait_minutes: int = int(_env("APPLY_WAIT_MINUTES", "60"))
    # After it finishes, the browser window stays open this long unless you close it (minutes).
    apply_keep_open_minutes: int = int(_env("APPLY_KEEP_OPEN_MINUTES", "120"))
    apply_max_pages: int = int(_env("APPLY_MAX_PAGES", "20"))

    # ---- C7 Job site check: reads the status on the company's site (e.g. Workday Candidate Home) --
    # Its own browser profile, so it never clashes with an apply-agent window. Never committed.
    site_check_profile_dir: Path = Path(
        _env("SITE_CHECK_PROFILE_DIR") or str(ROOT_DIR / "data" / "browser_profile_tracker")
    )
    # true = no window (it only reads); false = watch it work
    site_check_headless: bool = _env("SITE_CHECK_HEADLESS", "true").lower() == "true"

    # ---- Google Cloud storage (optional) -----------------------------------
    # Every saved resume / cover letter is also copied to gs://<bucket>/resumes/ when this is set.
    gcs_bucket: str = _env("GCS_BUCKET")
    # Service-account key .json kept OUTSIDE the repository (empty = default gcloud login).
    gcs_credentials_file: str = _env("GCS_CREDENTIALS_FILE")


settings = Settings()
