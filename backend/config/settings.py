"""Central configuration for the PaisaPal backend.

All settings are read from environment variables (or the backend/.env file).
Secrets such as GEMINI_API_KEY live ONLY here on the server and are never
sent to the React frontend.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PaisaPal API"
    app_version: str = "1.1.0"
    environment: str = "development"

    # Gemini. Empty means "not configured yet". The model id is read ONLY from here.
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_fallback_model: str = ""    # optional second model, tried once if the main one is overloaded
    gemini_timeout_seconds: int = 30   # per request
    gemini_max_attempts: int = 3       # 1 try + up to 2 retries for temporary errors (429/5xx/timeouts)

    # SQLite database file. A relative path is relative to the backend folder.
    database_path: str = "paisapal.db"

    # Login sessions: how long a token stays valid
    session_ttl_hours: int = 12

    # Sign-up also checks that the email's domain can receive mail (a DNS lookup of the domain only)
    email_dns_check: bool = True

    # Email account that sends password reset codes. Gmail needs an app password, not the normal one.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # Human approval: how long a pending destructive action can be approved
    approval_ttl_minutes: int = 5

    # Comma-separated list of frontend origins allowed to call the API
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def mail_configured(self) -> bool:
        return bool(self.smtp_user and self.smtp_password)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
