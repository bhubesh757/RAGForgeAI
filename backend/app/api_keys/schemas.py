"""API key request/response schemas."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.api.schemas import NAME_MAX_LENGTH, ApiModel, RequestModel


class ApiKeyScope(StrEnum):
    """What a key may be used for."""

    INVOKE = "invoke"
    MCP = "mcp"


DEFAULT_SCOPES: list[ApiKeyScope] = [ApiKeyScope.INVOKE, ApiKeyScope.MCP]


class ApiKeyCreate(RequestModel):
    """Create a key; scopes default to every scope."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    scopes: list[ApiKeyScope] = Field(default_factory=lambda: list(DEFAULT_SCOPES), min_length=1)


class ApiKeyUpdate(RequestModel):
    """Edit a key; ``rate_limit_per_minute: null`` restores the global default."""

    rate_limit_per_minute: int | None = Field(default=None, ge=1)


class ApiKeyOut(ApiModel):
    """A key without its secret token."""

    id: uuid.UUID
    name: str
    prefix: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    rate_limit_per_minute: int | None = None


class ApiKeyCreated(BaseModel):
    """Creation result: the full token is returned exactly once."""

    api_key: ApiKeyOut
    token: str


class ApiKeyList(BaseModel):
    """List wrapper for keys."""

    items: list[ApiKeyOut]
