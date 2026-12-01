"""Typed, validated application configuration.

Every tunable value (limits, defaults, model IDs, paths, timeouts) lives here and is
loaded from environment variables prefixed with ``RAGFORGE_``. Configuration is
validated once at startup via :func:`get_settings`.
"""

import base64
import binascii
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ASYNCPG_SCHEME = "postgresql+asyncpg://"
_INSECURE_DEV_JWT_SECRET = "dev-insecure-change-me-0123456789abcdef"  # noqa: S105


_ENCRYPTION_KEY_BYTES = 32


def _validate_encryption_key(value: str) -> None:
    """Ensure an explicit secrets key is urlsafe base64 of exactly 32 bytes."""
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, binascii.Error):
        raise ValueError("RAGFORGE_SECRETS_ENCRYPTION_KEY must be urlsafe base64") from None
    if len(raw) != _ENCRYPTION_KEY_BYTES:
        raise ValueError("RAGFORGE_SECRETS_ENCRYPTION_KEY must decode to exactly 32 bytes")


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
    # Secret manager (v0.2): urlsafe base64 of 32 bytes; falls back to HKDF(jwt_secret)
    secrets_encryption_key: SecretStr | None = None
    secret_value_max_chars: int = Field(default=8192, ge=16)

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
    # Wait out per-minute embedding quotas (e.g. Gemini free tier) instead of failing a document.
    embedding_rate_limit_wait_seconds: float = Field(default=65.0, ge=0, le=600)
    embedding_rate_limit_retries: int = Field(default=4, ge=0, le=20)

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
    gemini_model: str = "gemini-3.5-flash"
    # Fast, cheap model for AI helper calls (pipeline query expansion, builder, copilot).
    gemini_fast_model: str = "gemini-3.1-flash-lite"
    pipeline_run_timeout_seconds: float = Field(default=240.0, gt=0)
    gemini_models: list[str] = [
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
        "gemini-3.1-pro-preview",
    ]
    # Gemini 3.x "thinking" tokens count against maxOutputTokens: request a low thinking level
    # (None = model default) and add headroom so max_tokens is the visible answer budget.
    gemini_thinking_level: str | None = "low"
    # Wait out Gemini 429s whose suggested retry delay is at most this long (free-tier RPM limits).
    gemini_rate_limit_max_wait_seconds: float = Field(default=30.0, ge=0, le=300)
    gemini_thinking_headroom_tokens: int = Field(default=2048, ge=0, le=32000)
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

    # Orchestration / agents (Agent 1, v0.2)
    agent_default_max_steps: int = Field(default=6, ge=1, le=50)
    agent_max_steps_limit: int = Field(default=12, ge=1, le=50)  # hard cap per agent run
    agent_tool_timeout_seconds: float = Field(default=30.0, gt=0)
    agent_tool_result_max_chars: int = Field(default=8000, ge=200)
    agent_step_preview_chars: int = Field(default=500, ge=50)
    agent_max_tools: int = Field(default=64, ge=1, le=512)
    calculator_max_expression_chars: int = Field(default=500, ge=10)
    calculator_max_exponent: int = Field(default=1000, ge=1)

    # API keys, deployments and MCP (Agent 2, v0.2)
    public_api_base_url: str | None = None  # e.g. https://api.example.com (no api_prefix)
    api_key_random_bytes: int = Field(default=32, ge=24, le=128)
    api_key_display_prefix_chars: int = Field(default=10, ge=6, le=16)
    rate_limit_window_seconds: float = Field(default=60.0, gt=0)
    deployment_rate_limit_requests: int = Field(default=60, ge=1)
    mcp_rate_limit_requests: int = Field(default=300, ge=1)
    deployment_invoke_timeout_seconds: float = Field(default=300.0, gt=0)
    deployment_cancel_grace_seconds: float = Field(default=10.0, gt=0)
    deployment_max_input_chars: int = Field(default=32_000, ge=100)
    # v0.5 public chat, web sources and platform limits
    public_chat_max_message_chars: int = Field(default=2000, ge=1)
    public_chat_ip_rate_per_min: int = Field(default=10, ge=1)
    public_chat_default_rate_per_min: int = Field(default=30, ge=1)
    public_chat_max_rate_per_min: int = Field(default=60, ge=1)
    public_chat_global_rate_per_min: int = Field(default=120, ge=1)
    public_chat_default_daily_cap: int = Field(default=200, ge=1)
    public_chat_max_daily_cap: int = Field(default=2000, ge=1)
    conversation_history_messages: int = Field(default=6, ge=0)
    conversation_history_max_chars: int = Field(default=4000, ge=0)
    conversation_max_messages: int = Field(default=50, ge=2)
    conversation_max_per_deployment: int = Field(default=1000, ge=1)
    trusted_proxy_count: int = Field(default=0, ge=0, le=10)
    web_fetch_timeout_seconds: float = Field(default=10.0, gt=0)
    web_fetch_max_bytes: int = Field(default=2_000_000, ge=1024)
    web_fetch_max_redirects: int = Field(default=3, ge=0, le=10)
    web_fetch_min_interval_seconds: float = Field(default=1.0, ge=0)
    web_fetch_user_agent: str = (
        "RAGForgeBot/0.5 (+https://github.com/bhubesh757/RAGForgeAI; respects robots.txt)"
    )
    web_source_max_pages: int = Field(default=20, ge=1)
    web_source_default_pages: int = Field(default=10, ge=1)
    web_source_crawl_depth: int = Field(default=2, ge=0, le=5)
    web_sources_per_kb: int = Field(default=10, ge=1)
    sample_project_per_hour: int = Field(default=3, ge=1)
    api_key_max_rate_per_min: int = Field(default=600, ge=1)
    mcp_protocol_versions: list[str] = ["2025-06-18", "2025-03-26", "2024-11-05"]
    mcp_max_request_bytes: int = Field(default=1024 * 1024, ge=1024)
    mcp_tool_result_max_chars: int = Field(default=50_000, ge=1000)
    mcp_client_timeout_seconds: float = Field(default=30.0, gt=0)
    mcp_client_max_response_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    mcp_client_max_tools: int = Field(default=200, ge=1)
    mcp_client_max_list_pages: int = Field(default=10, ge=1)
    # Default: True in development/test, False in production (see _default_mcp_networks)
    mcp_allow_private_networks: bool = False

    @model_validator(mode="before")
    @classmethod
    def _default_mcp_networks(cls, data: Any) -> Any:
        """Allow private MCP targets by default only outside production (SSRF guard)."""
        if isinstance(data, dict) and data.get("mcp_allow_private_networks") in (None, ""):
            environment = str(data.get("environment") or Environment.DEVELOPMENT.value)
            return {
                **data,
                "mcp_allow_private_networks": environment.lower() != Environment.PRODUCTION.value,
            }
        return data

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
        if (
            self.secrets_encryption_key is not None
            and self.secrets_encryption_key.get_secret_value()
        ):
            _validate_encryption_key(self.secrets_encryption_key.get_secret_value())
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
