import binascii
from base64 import b64decode
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

BACKEND = Path(__file__).resolve().parents[2]


def decode_key(value: str, name: str) -> bytes:
    try:
        if not value or any(c in value for c in "+/"):
            raise ValueError
        key = b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError
    except (ValueError, binascii.Error):
        raise ValueError(f"{name} must contain 32 bytes encoded as base64url.") from None
    return key


class Settings(BaseSettings):
    # The CLI may have pulled a different branch at the repo root. Keep the API isolated.
    model_config = SettingsConfigDict(
        env_file=BACKEND / ".env",
        env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True,
    )
    database_url: str = Field(default="", repr=False)
    database_url_direct: str = Field(default="", repr=False)
    test_database_url: str = Field(default="", repr=False)
    testing: bool = False
    frontend_origin: str = "http://localhost:5173"
    google_client_id: str = ""
    google_client_secret: str = Field(default="", repr=False)
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    gmail_client_id: str = ""
    gmail_client_secret: str = Field(default="", repr=False)
    gmail_redirect_uri: str = ""
    token_encryption_key: str = Field(default="", repr=False)
    mailbox_id_key: str = Field(default="", repr=False)
    gmail_lookback_days: int = Field(30, ge=1, le=90)
    gmail_message_cap: int = Field(100, ge=1, le=250)
    gmail_excerpt_chars: int = Field(2000, ge=1, le=4000)
    gmail_include_promotions: bool = False
    gmail_include_social: bool = False
    sync_worker_enabled: bool = True
    sync_interval_minutes: int = Field(30, ge=1, le=1440)
    cookie_secure: bool = True
    access_ttl_minutes: int = Field(15, ge=1, le=60)
    refresh_ttl_days: int = Field(7, ge=1, le=30)
    demo_enabled: bool = True
    demo_ttl_hours: int = Field(24, ge=1, le=48)
    login_attempts: int = Field(10, ge=1, le=100)
    login_window_seconds: int = Field(60, ge=1, le=3600)

    @field_validator("frontend_origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        origin = urlsplit(value)
        if (not origin.hostname or origin.username or origin.query or origin.fragment
                or origin.path not in ("", "/") or origin.scheme not in {"http", "https"}):
            raise ValueError("Set FRONTEND_ORIGIN to one explicit web origin.")
        return value.rstrip("/")

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.google_redirect_uri)

    @property
    def gmail_enabled(self) -> bool:
        return bool(self.gmail_client_id and self.gmail_client_secret and self.gmail_redirect_uri)

    @model_validator(mode="after")
    def validate_gmail(self):
        if self.gmail_enabled:
            encryption_key = decode_key(self.token_encryption_key, "TOKEN_ENCRYPTION_KEY")
            identity_key = decode_key(self.mailbox_id_key, "MAILBOX_ID_KEY")
            if encryption_key == identity_key:
                raise ValueError("Use separate values for TOKEN_ENCRYPTION_KEY and MAILBOX_ID_KEY.")
            callback = urlsplit(self.gmail_redirect_uri)
            local = callback.scheme == "http" and callback.hostname in {"localhost", "127.0.0.1"}
            if (not callback.hostname or not (local or callback.scheme == "https")
                    or callback.username or callback.query or callback.fragment
                    or callback.path != "/api/v1/accounts/gmail/callback"):
                raise ValueError("GMAIL_REDIRECT_URI must use the Gmail callback path and HTTPS outside localhost.")
        return self

    def connection_url(self, *, migrations: bool = False) -> URL:
        if self.testing:
            # Never fall through to production variables, even for a missing or invalid test URL.
            if self.test_database_url not in {"sqlite:///:memory:", "sqlite+pysqlite:///:memory:"}:
                raise ValueError("Tests require an in-memory SQLite TEST_DATABASE_URL.")
            return make_url(self.test_database_url)

        name = "DATABASE_URL_DIRECT" if migrations else "DATABASE_URL"
        try:
            url = make_url(self.database_url_direct if migrations else self.database_url)
        except (ArgumentError, ValueError):
            raise ValueError(f"Set {name} to a valid Neon PostgreSQL connection URL.") from None
        if url.drivername not in {"postgresql", "postgresql+psycopg", "postgres"} or not url.host:
            raise ValueError(f"{name} must be a PostgreSQL URL.")
        if url.query.get("sslmode") != "require":
            raise ValueError(f"{name} must include sslmode=require.")
        if migrations and "-pooler." in url.host:
            raise ValueError("Alembic needs a direct URL without -pooler.")
        if not migrations and url.host.endswith(".neon.tech") and "-pooler." not in url.host:
            raise ValueError("Use the pooled Neon endpoint for DATABASE_URL.")
        return url.set(drivername="postgresql+psycopg")
