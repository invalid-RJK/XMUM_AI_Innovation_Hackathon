"""Runtime settings, read from environment variables.

Locally everything works with no configuration (SQLite + files under data/).
On Vercel (`VERCEL` is set by the platform) the disk is not persistent, so the
database, file storage and signing secret must come from the environment; see
the "Deployment (Vercel)" section in CLAUDE.md.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ON_VERCEL = bool(os.environ.get("VERCEL"))

# Pasted secrets often carry a stray space or newline. An HTTP client that rejects such a header value
# quotes it, secret included, in its exception and debug log, so strip before anything reads them.
for _name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "BLOB_READ_WRITE_TOKEN", "CRON_SECRET", "LA_SECRET_KEY"):
    if _name in os.environ:
        os.environ[_name] = os.environ[_name].strip()


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    return default if raw is None or raw == "" else raw.strip().lower() in {"1", "true", "yes", "on"}


def _database_url() -> str | None:
    """Normalise provider URLs (postgres://...) to the psycopg 3 driver."""
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        return None
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    on_vercel: bool = ON_VERCEL
    # Only /tmp is writable on Vercel; it is scratch space, never the source of truth.
    data_dir: Path = field(default_factory=lambda: Path(
        os.environ.get("LA_DATA_DIR") or ("/tmp/momosaai" if ON_VERCEL else BACKEND_ROOT / "data")))
    database_url_env: str | None = field(default_factory=_database_url)
    # "local" (files under data/uploads) or "blob" (private Vercel Blob store).
    storage_backend: str = field(default_factory=lambda: os.environ.get(
        "LA_STORAGE", "blob" if ON_VERCEL else "local").strip().lower())
    secret_key: str | None = field(default_factory=lambda: os.environ.get("LA_SECRET_KEY") or None)
    cron_secret: str | None = field(default_factory=lambda: os.environ.get("CRON_SECRET") or None)
    # In-process loop that closes inquiries at their deadline. Off on Vercel (no long-running process);
    # there, expired inquiries are closed on request and by the cron endpoint.
    deadline_watcher: bool = field(default_factory=lambda: _flag("LA_DEADLINE_WATCHER", not ON_VERCEL))
    # Seconds between checks for inquiries whose deadline has passed.
    deadline_check_interval: float = float(os.environ.get("LA_DEADLINE_CHECK_SECONDS", "3"))
    # Min seconds between on-request sweeps per instance (cheap guard against doing it on every request).
    request_sweep_interval: float = float(os.environ.get("LA_REQUEST_SWEEP_SECONDS", "5"))
    # Seed demo data into an empty database at startup. Off by default when deployed: use `python -m app.seed`.
    seed_demo_data: bool = field(default_factory=lambda: _flag("LA_SEED_DEMO", not ON_VERCEL))
    # Show the demo-account quick fill on the sign-in page. Never on a public deployment.
    show_demo_logins: bool = field(default_factory=lambda: _flag("LA_SHOW_DEMO_LOGINS", not ON_VERCEL))
    # Trust X-Forwarded-For style headers for the client IP (true behind Vercel's proxy).
    trust_proxy_headers: bool = field(default_factory=lambda: _flag("LA_TRUST_PROXY", ON_VERCEL))
    # Base URL of the web app, used to build public survey links.
    public_app_url: str = field(default_factory=lambda: os.environ.get("LA_PUBLIC_APP_URL", "http://localhost:5173").rstrip("/"))
    token_ttl_hours: int = 12
    # Claude (agent steps 1, 2, 5, 6). "auto": on when ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN is set;
    # "on": always try (any credential the SDK finds); "off": rule-based only. Every step falls back
    # to its rule-based version when Claude is off, fails, refuses or returns invalid output.
    llm_mode: str = field(default_factory=lambda: os.environ.get("LA_LLM", "auto").strip().lower())
    llm_model: str = field(default_factory=lambda: os.environ.get("LA_LLM_MODEL", "claude-sonnet-5-5"))
    # Cheaper model for simple, high-volume work (comment clustering).
    llm_fast_model: str = field(default_factory=lambda: os.environ.get("LA_LLM_FAST_MODEL", "claude-haiku-5-5"))
    # Per API request timeout and the total time one pipeline (e.g. closing an inquiry) may spend on Claude,
    # kept well inside Vercel's 300 s function limit.
    llm_request_timeout: float = float(os.environ.get("LA_LLM_TIMEOUT_SECONDS", "90"))
    llm_budget_seconds: float = float(os.environ.get("LA_LLM_BUDGET_SECONDS", "200"))

    # Reading an upload: someone is waiting on the page, and the rule-based parser is ready to take over.
    llm_ingest_seconds: float = float(os.environ.get("LA_LLM_INGEST_SECONDS", "60"))

    @property
    def database_url(self) -> str:
        if self.database_url_env:
            return self.database_url_env
        db = self.data_dir / "momosaai.db"
        legacy = self.data_dir / "lecture_assist.db"  # local databases created before the MomosaAI rename
        return f"sqlite:///{legacy if legacy.exists() and not db.exists() else db}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


settings = Settings()


def check_deployment_settings() -> None:
    """Fail fast on Vercel when a setting would silently lose data or break sign-in."""
    if not settings.on_vercel:
        return
    missing = []
    if not settings.secret_key:
        missing.append("LA_SECRET_KEY")
    if settings.is_sqlite:
        missing.append("DATABASE_URL (Postgres)")
    if settings.storage_backend != "blob":
        missing.append("LA_STORAGE=blob")
    if missing:
        raise RuntimeError("Deployed without required settings: " + ", ".join(missing))


check_deployment_settings()
if settings.is_sqlite or settings.storage_backend == "local":
    settings.data_dir.mkdir(parents=True, exist_ok=True)
if settings.storage_backend == "local":
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
