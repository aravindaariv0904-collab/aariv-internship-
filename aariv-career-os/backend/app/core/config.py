"""Application settings loaded strictly from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "testing", "production"] = "development"
    app_name: str = "AARIV Career OS"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    database_url: str = (
        "postgresql+psycopg://aariv_user:aariv_local_dev_pass@localhost:5432/aariv_career_os"
    )

    session_secret_key: str = Field(
        default="dev-only-change-before-production-minimum-32-chars",
        min_length=32,
    )
    encryption_master_key: str = ""
    encryption_previous_keys: str = ""
    session_cookie_name: str = "aariv_session"
    session_cookie_secure: bool = False
    session_expire_hours: int = 24
    single_user_registration_lock: bool = False
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    max_request_body_mb: int = 8

    rate_limit_auth_per_minute: int = 15
    rate_limit_api_per_minute: int = 120

    document_storage_dir: str = "./storage/documents"
    backup_metadata_path: str = "./storage/backups/last_backup_status.json"
    max_upload_size_mb: int = 5

    # Phase 7: Gmail OAuth (Read-Only Default; outbound sending strictly disabled)
    gmail_oauth_client_id: str = ""
    gmail_oauth_client_secret: str = ""
    gmail_oauth_redirect_uri: str = "http://localhost:8000/api/v1/integrations/gmail/callback"
    outbound_email_enabled: bool = False

    # Phase 8: Firebase Cloud Messaging (Android PWA Push — Free Spark Plan)
    fcm_project_id: str = ""
    fcm_service_account_path: str = ""
    fcm_vapid_public_key: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def encryption_previous_keys_list(self) -> list[str]:
        return [k.strip() for k in self.encryption_previous_keys.split(",") if k.strip()]

    @field_validator("session_cookie_secure", mode="before")
    @classmethod
    def coerce_bool(cls, v: object) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.strip().lower() in {"1", "true", "yes", "on"}
        return bool(v)

    def validate_production_config(self) -> list[str]:
        """Return list of blocking misconfigurations when running in production."""
        errors: list[str] = []
        if "dev-only-change-before-production" in self.session_secret_key or len(
            self.session_secret_key.strip()
        ) < 32:
            errors.append("SESSION_SECRET_KEY must be a non-default secret (>= 32 chars).")
        if not self.encryption_master_key.strip():
            errors.append("ENCRYPTION_MASTER_KEY must be set in production.")
        if not self.session_cookie_secure:
            errors.append("SESSION_COOKIE_SECURE must be true in production (HTTPS required).")
        if "*" in self.cors_origins_list or not self.cors_origins_list:
            errors.append("CORS_ORIGINS must be an explicit allowlist without wildcards.")
        if not self.frontend_url.lower().startswith("https://"):
            errors.append("FRONTEND_URL must use https:// in production.")
        if "aariv_local_dev_pass" in self.database_url:
            errors.append("DATABASE_URL must not use the local development password in production.")
        if self.outbound_email_enabled:
            errors.append("OUTBOUND_EMAIL_ENABLED must remain false (read-only Gmail mode).")
        return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()
