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


class Settings:
    def __init__(self) -> None:
        self.database_url: str = _normalise_db_url(
            os.getenv("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'policypilot.db').as_posix()}")
        )
        self.jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-secret-change-me-in-production-please")
        self.jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

        # AI: "auto" = use Gemini when a key is present, otherwise mock.
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.ai_mode: str = os.getenv("AI_MODE", "auto").lower()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.gemini_embed_model: str = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.embed_dim: int = 768

        self.max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "10"))
        # max AI conflict checks per upload (each is one Gemini call; keeps cost/quota predictable)
        self.contradiction_checks: int = int(os.getenv("CONTRADICTION_CHECKS", "12"))
        self.seed_demo: bool = os.getenv("SEED_DEMO", "false").lower() in ("1", "true", "yes")
        self.show_demo_accounts: bool = os.getenv("SHOW_DEMO_ACCOUNTS", "true").lower() in ("1", "true", "yes")
        self.cors_origins: list[str] = [
            o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
        self.frontend_dist: Path = Path(os.getenv("FRONTEND_DIST", str(ROOT_DIR / "frontend" / "dist")))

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
