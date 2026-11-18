"""Application configuration.

Settings come from the environment (and the repository-root ``.env`` file
in local development). No secret has a real default value. Supabase
settings are optional and unused in M0 Gate 1 (Gate 2 is deferred and not
authorised); they exist here only so the names are fixed early.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_name: str = "pactscope-api"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://pactscope_app@127.0.0.1:5433/pactscope_dev"
    database_url_test: str = "postgresql+psycopg://pactscope_app@127.0.0.1:5433/pactscope_test"
    # Superuser URL is used ONLY by local scripts/tests to set up fixtures.
    # The application server never uses it.
    database_url_superuser: str | None = None

    # Local-only development auth secret (HS256). Never a production secret.
    # Empty means local dev-token issuance is disabled.
    local_auth_jwt_secret: str = ""

    # PactScope web runs on :3001 (:3000 is PayableFix's web on this
    # machine, so it is deliberately NOT allowed here).
    cors_origins: list[str] = [
        "http://127.0.0.1:3001",
        "http://localhost:3001",
    ]

    # Hosted Supabase — TBD / Gate 2 (deferred, not authorised in M0).
    # L2 adds the JWT verifier (app/auth/supabase.py), which reads the
    # issuer and JWKS URL ONLY from these fixed settings — never from a
    # token. The verifier is not wired into any route until Gate 2.
    auth_mode: Literal["local", "supabase"] = "local"
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    storage_bucket: str = "pactscope-documents"

    # Proposed M0 default; pilot limit is TBD (PRD OQ-03).
    max_upload_bytes: int = 10_485_760
    max_document_pages: int = 100

    # M1 upload/storage/extraction settings (docs/m1/01 §7, 02 §1).
    # All bounds are founder-approved defaults; a wrong value fails
    # startup validation (pydantic), never silently.
    storage_backend: Literal["local", "supabase"] = "local"
    storage_local_root: Path = _REPO_ROOT / "storage"
    max_concurrent_uploads: int = 2
    max_concurrent_extractions: int = 2
    extraction_timeout_seconds: int = 60
    extraction_worker_kill_grace_seconds: int = 5
    extraction_worker_max_rss_mb: int = 512
    stale_processing_minutes: int = 15
    max_uploads_per_hour_per_user: int = 10


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
