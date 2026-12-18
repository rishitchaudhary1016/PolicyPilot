"""All settings in one place.

Every setting comes from an environment variable (or a `.env` file in the
project root), so the same code runs on a laptop, in tests, in Docker and in
the cloud without changes. Sensible defaults mean the app starts with zero
configuration: SQLite database + AI "mock" mode (no API key needed).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]          # .../PolicyPilot
load_dotenv(ROOT_DIR / ".env")


def _normalise_db_url(url: str) -> str:
    """Cloud providers hand out URLs like postgres://...; SQLAlchemy wants
    postgresql+psycopg://... (the '+psycopg' picks the driver we installed)."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _env(name: str, default: str) -> str:
    """Environment value, or the default when the variable is missing OR empty
    (a `.env` line like `DATABASE_URL=` means "use the default")."""
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _flag(name: str, default: str) -> bool:
    return _env(name, default).lower() in ("1", "true", "yes")


class Settings:
    def __init__(self) -> None:
        self.database_url: str = _normalise_db_url(
            _env("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'policypilot.db').as_posix()}")
        )
        self.jwt_secret: str = _env("JWT_SECRET", "dev-only-secret-change-me-in-production-please")
        self.jwt_expire_minutes: int = int(_env("JWT_EXPIRE_MINUTES", "720"))

        # AI: "auto" = use Gemini when a key is present, otherwise mock.
        self.gemini_api_key: str = _env("GEMINI_API_KEY", "")
        self.ai_mode: str = _env("AI_MODE", "auto").lower()
        # flash-lite first: on the free tier it answers in 1-2 s, while flash can queue for a minute.
        self.gemini_model: str = _env("GEMINI_MODEL", "gemini-3.5-flash-lite")
        # Used in order when the main model is out of budget or too slow (each model has its own limit).
        self.gemini_fallback_models: list[str] = [
            m.strip() for m in _env("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash").split(",") if m.strip()
        ]
        # Seconds one Gemini request may take before the app moves on (next model, then offline).
        self.gemini_timeout: float = float(_env("GEMINI_TIMEOUT", "20"))
        self.gemini_embed_model: str = _env("GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.embed_dim: int = 768
        # Daily request budget PER CHAT MODEL. Keep it a little under the free-tier limit shown in
        # Google AI Studio (20/day for new keys in Dec 2026), so the app stops before Google refuses.
        self.gemini_daily_budget: int = int(_env("GEMINI_DAILY_BUDGET", "18"))
        # Requests per model that only answers may use; extras (conflict checks, summaries,
        # topic labels) get the rest. Answers to employees always come first.
        self.gemini_answer_reserve: int = int(_env("GEMINI_ANSWER_RESERVE", "12"))
        # Scripts (evaluation) may wait out per-minute limits; the web app never waits long.
        self.gemini_patient: bool = _flag("GEMINI_PATIENT", "false")

        self.max_upload_mb: int = int(_env("MAX_UPLOAD_MB", "10"))
        # max AI conflict checks per upload (each is one Gemini call; keeps cost/quota predictable)
        self.contradiction_checks: int = int(_env("CONTRADICTION_CHECKS", "6"))
        self.seed_demo: bool = _flag("SEED_DEMO", "false")
        # Fair-use caps, so one visitor cannot use up the day's AI quota.
        self.questions_per_user_per_day: int = int(_env("QUESTIONS_PER_USER_PER_DAY", "40"))
        self.questions_per_sandbox_per_day: int = int(_env("QUESTIONS_PER_SANDBOX_PER_DAY", "60"))
        # Live demo: every visitor gets a private copy ("sandbox") of a demo company.
        self.demo_enabled: bool = _flag("DEMO_ENABLED", "true")
        self.sandbox_hours: int = int(_env("SANDBOX_HOURS", "24"))
        self.max_sandboxes: int = int(_env("MAX_SANDBOXES", "300"))
        self.sandboxes_per_ip_per_hour: int = int(_env("SANDBOXES_PER_IP_PER_HOUR", "10"))
        self.cors_origins: list[str] = [
            o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
        self.frontend_dist: Path = Path(_env("FRONTEND_DIST", str(ROOT_DIR / "frontend" / "dist")))

    @property
    def effective_ai_mode(self) -> str:
        if self.ai_mode == "gemini":
            return "gemini"
        if self.ai_mode == "mock":
            return "mock"
        return "gemini" if self.gemini_api_key else "mock"

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


settings = Settings()
