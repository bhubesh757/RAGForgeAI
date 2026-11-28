"""Typed, validated application configuration.

Every tunable value (limits, defaults, model IDs, paths, timeouts) lives here and is
loaded from environment variables prefixed with ``RAGFORGE_``. Configuration is
validated once at startup via :func:`get_settings`.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ASYNCPG_SCHEME = "postgresql+asyncpg://"
_INSECURE_DEV_JWT_SECRET = "dev-insecure-change-me-0123456789abcdef"  # noqa: S105


class Environment(StrEnum):
    """Deployment environment."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """All runtime configuration for the backend, API process and worker."""

    model_config = SettingsConfigDict(
        env_prefix="RAGFORGE_", env_file=(".env", "../.env"), extra="ignore"
    )

    environment: Environment = Environment.DEVELOPMENT
    app_name: str = "RAGForge"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+asyncpg://ragforge:ragforge@localhost:5433/ragforge"
    db_pool_size: int = Field(default=10, ge=1)
    db_echo: bool = False

    # Security / auth
    jwt_secret: SecretStr = SecretStr(_INSECURE_DEV_JWT_SECRET)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = Field(default=60 * 12, ge=5)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    min_password_length: int = Field(default=8, ge=8)
    max_password_length: int = Field(default=1024, ge=64)  # Agent 3 addition (DoS guard)

    # Storage
    storage_root: Path = Path("./var/storage")

    # Uploads / ingestion
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    allowed_upload_extensions: list[str] = [".pdf", ".txt", ".md", ".markdown", ".docx", ".csv"]
    max_extracted_chars: int = Field(default=5_000_000, ge=1000)
    parse_timeout_seconds: float = Field(default=120.0, gt=0)
    default_chunk_size: int = Field(default=1000, ge=100, le=8000)
    default_chunk_overlap: int = Field(default=150, ge=0, le=2000)
    embedding_batch_size: int = Field(default=64, ge=1, le=2048)

    # Embedding providers
    default_embedding_provider: str = "local-hash"
    local_hash_embedding_dimension: int = Field(default=384, ge=16, le=4096)
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimension: int = 1536
    provider_timeout_seconds: float = Field(default=60.0, gt=0)
    provider_max_retries: int = Field(default=2, ge=0, le=10)

    # LLM providers
    default_llm_provider: str = "local-extractive"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = "gemini-2.5-flash"
    gemini_models: list[str] = ["gemini-2.5-flash", "gemini-2.5-pro"]
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimension: int = Field(default=768, ge=128, le=3072)
    default_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    default_max_output_tokens: int = Field(default=1024, ge=1, le=64000)

    # Retrieval
    default_top_k: int = Field(default=5, ge=1, le=100)
    max_top_k: int = Field(default=50, ge=1, le=500)
    default_score_threshold: float = Field(default=0.0, ge=-1.0, le=1.0)

    # Runtime / jobs
    node_default_timeout_seconds: float = Field(default=120.0, gt=0)
    run_timeout_seconds: float = Field(default=600.0, gt=0)
    max_flow_nodes: int = Field(default=200, ge=1)
    job_poll_interval_seconds: float = Field(default=1.0, gt=0)
    job_max_attempts: int = Field(default=3, ge=1, le=20)
    job_lock_timeout_seconds: float = Field(default=900.0, gt=0)
    sse_poll_interval_seconds: float = Field(default=0.25, gt=0)
    sse_keepalive_seconds: float = Field(default=15.0, gt=0)
    # Agent 3 additions (runtime/jobs/API limits)
    job_retry_backoff_base_seconds: float = Field(default=2.0, gt=0)
    job_retry_backoff_max_seconds: float = Field(default=300.0, gt=0)
    job_error_max_chars: int = Field(default=2000, ge=100)
    run_cancel_poll_interval_seconds: float = Field(default=0.5, gt=0)
    node_retry_backoff_seconds: float = Field(default=1.0, ge=0)
    runs_list_limit: int = Field(default=200, ge=1)
    overview_recent_runs: int = Field(default=5, ge=1, le=100)
    playground_max_question_chars: int = Field(default=8000, ge=100)

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg_driver(cls, value: str) -> str:
        """Accept plain ``postgres://`` / ``postgresql://`` URLs (as hosting providers issue)."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return _ASYNCPG_SCHEME + value.removeprefix(prefix)
        return value

    @model_validator(mode="after")
    def _validate_production(self) -> "Settings":
        """Refuse insecure defaults outside development and tests."""
        if self.default_chunk_overlap >= self.default_chunk_size:
            raise ValueError("default_chunk_overlap must be smaller than default_chunk_size")
        if self.default_top_k > self.max_top_k:
            raise ValueError("default_top_k must not exceed max_top_k")
        if self.environment is Environment.PRODUCTION:
            if self.jwt_secret.get_secret_value() == _INSECURE_DEV_JWT_SECRET:
                raise ValueError("RAGFORGE_JWT_SECRET must be set in production")
            if len(self.jwt_secret.get_secret_value()) < 32:
                raise ValueError("RAGFORGE_JWT_SECRET must be at least 32 characters")
            if any("*" in origin for origin in self.cors_origins):
                raise ValueError("Wildcard CORS origins are not allowed in production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide validated settings (cached)."""
    return Settings()
