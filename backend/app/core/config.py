"""Environment-driven application configuration using Pydantic Settings."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List

from dotenv import dotenv_values
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
BACKEND_ENV_FILE = PROJECT_ROOT / "backend" / ".env"


def load_environment_files() -> List[str]:
    """Load root .env and backend/.env safely independent of current working directory.

    - Never overwrites an already-set non-empty environment variable.
    - Never replaces an existing key with an empty value.
    - Returns names of loaded env files (never values).
    """
    loaded: List[str] = []
    for env_path in (DEFAULT_ENV_FILE, BACKEND_ENV_FILE):
        if not env_path.exists() or not env_path.is_file():
            continue
        values = dotenv_values(env_path, encoding="utf-8")
        for key, raw_val in values.items():
            if not key or raw_val is None:
                continue
            val = raw_val.strip()
            if not val:
                continue
            existing = os.environ.get(key, "").strip()
            if not existing:
                os.environ[key] = val
        loaded.append("root/.env" if env_path == DEFAULT_ENV_FILE else "backend/.env")
    return loaded


def detected_env_files() -> List[str]:
    """Return which supported .env locations exist on disk (no contents exposed)."""
    found: List[str] = []
    if DEFAULT_ENV_FILE.exists():
        found.append(".env")
    if BACKEND_ENV_FILE.exists():
        found.append("backend/.env")
    return found


# Ensure env files are loaded on module import regardless of cwd
load_environment_files()


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=(str(DEFAULT_ENV_FILE), str(BACKEND_ENV_FILE)),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ReviewX AI"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    api_v1_prefix: str = "/api"

    # Database (swap DATABASE_URL to postgresql+psycopg://... for Postgres)
    database_url: str = Field(
        default=f"sqlite:///{(PROJECT_ROOT / 'backend' / 'reviewx.db').as_posix()}"
    )

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Public deployment protection & rate limiting (safe default: restrict public live LLM)
    enable_public_live_llm: bool = False
    public_api_key: str = ""
    rate_limit_per_minute: int = 120
    llm_rate_limit_per_minute: int = 15

    # Upload limits & safety guards
    max_upload_size_mb: int = 10
    max_zip_files: int = 100
    max_zip_uncompressed_mb: int = 25
    max_file_chars: int = 120_000
    allowed_extensions: List[str] = [".py"]

    # LLM provider abstraction (Gemini-only external provider)
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2
    llm_temperature: float = 0.1

    gemini_api_key: str = ""
    google_api_key: str = ""

    @model_validator(mode="after")
    def _apply_key_aliases(self) -> "Settings":
        # Backward-compatible alias: accept GOOGLE_API_KEY only when GEMINI_API_KEY is unset
        if not self.gemini_api_key.strip() and self.google_api_key.strip():
            self.gemini_api_key = self.google_api_key.strip()
        # Reject insecure wildcard CORS with credentials in production
        if self.app_env.strip().lower() == "production" and "*" in self.cors_origin_list:
            raise ValueError("Wildcard CORS_ORIGINS='*' is not permitted when APP_ENV=production.")
        return self

    # Static analysis
    enable_semgrep: bool = True
    semgrep_timeout_seconds: int = 30

    # Repository Intelligence & Embeddings
    embedding_provider: str = "local"  # local | gemini
    embedding_model: str = "tfidf-lsa-local-v1"
    embedding_dimensions: int = 128
    max_chunk_chars: int = 4000
    max_context_chars: int = 36_000
    max_repo_files: int = 200
    max_repo_total_chars: int = 1_500_000

    # Multi-Agent Review System
    multi_agent_mode: str = "sequential"  # sequential | parallel
    multi_agent_max_concurrency: int = 3
    multi_agent_timeout_seconds: int = 45
    multi_agent_max_retries: int = 1
    multi_agent_agent_token_budget: int = 12_000
    multi_agent_enable_verification: bool = True
    multi_agent_enable_test_gen: bool = True

    # Sample project location
    sample_project_dir: Path = Field(default=PROJECT_ROOT / "sample_project" / "app")

    @property
    def cors_origin_list(self) -> List[str]:
        origins: List[str] = []
        seen = set()
        for raw_origin in self.cors_origins.split(","):
            origin = raw_origin.strip().rstrip("/")
            if origin and origin not in seen:
                seen.add(origin)
                origins.append(origin)
        return origins

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_zip_uncompressed_bytes(self) -> int:
        return self.max_zip_uncompressed_mb * 1024 * 1024

    def has_api_key(self, provider: str | None = None) -> bool:
        target = (provider or self.llm_provider).strip().lower()
        if target == "gemini":
            return bool(self.gemini_api_key.strip())
        return False


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


def reload_settings() -> Settings:
    """Re-read .env files and return a fresh Settings instance without leaking secrets."""
    load_environment_files()
    get_settings.cache_clear()
    return get_settings()
