"""MCP server registration (client side) and connection-info schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.api.schemas import NAME_MAX_LENGTH, ApiModel, RequestModel

SECRET_NAME_PATTERN = r"^[A-Z][A-Z0-9_]{0,63}$"  # noqa: S105  (a name pattern)
HEADER_NAME_PATTERN = r"^[A-Za-z0-9-]{1,100}$"
URL_MAX_LENGTH = 2048
DEFAULT_HEADER_NAME = "Authorization"
_FORBIDDEN_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "content-type",
        "accept",
        "connection",
        "transfer-encoding",
        "mcp-session-id",
        "mcp-protocol-version",
    }
)


def _check_header_name(value: str) -> str:
    if value.lower() in _FORBIDDEN_HEADERS:
        raise ValueError(f"The '{value}' header cannot be used for credentials")
    return value


class McpServerCreate(RequestModel):
    """Register an external MCP server. ``headers_credential`` is a project secret NAME."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    url: str = Field(min_length=1, max_length=URL_MAX_LENGTH)
    headers_credential: str | None = Field(default=None, pattern=SECRET_NAME_PATTERN)
    header_name: str = Field(default=DEFAULT_HEADER_NAME, pattern=HEADER_NAME_PATTERN)
    enabled: bool = True

    @field_validator("header_name")
    @classmethod
    def _header(cls, value: str) -> str:
        return _check_header_name(value)


class McpServerUpdate(RequestModel):
    """Change any registration field (``headers_credential: null`` removes the credential)."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    url: str | None = Field(default=None, min_length=1, max_length=URL_MAX_LENGTH)
    headers_credential: str | None = Field(default=None, pattern=SECRET_NAME_PATTERN)
    header_name: str | None = Field(default=None, pattern=HEADER_NAME_PATTERN)
    enabled: bool | None = None

    @field_validator("header_name")
    @classmethod
    def _header(cls, value: str | None) -> str | None:
        return None if value is None else _check_header_name(value)


class McpToolOut(BaseModel):
    """A tool advertised by an external server."""

    name: str
    description: str = ""
    input_schema: dict[str, Any] = {}


class McpServerOut(ApiModel):
    """A registered external MCP server (never includes credential values)."""

    id: uuid.UUID
    name: str
    url: str
    header_name: str
    headers_credential: str | None
    enabled: bool
    tools: list[McpToolOut]
    last_refreshed_at: datetime | None
    created_at: datetime


class McpServerList(BaseModel):
    """List wrapper for MCP servers."""

    items: list[McpServerOut]


class McpRefreshOut(BaseModel):
    """Tools discovered by a refresh."""

    tools: list[McpToolOut]


class McpCallRequest(RequestModel):
    """Call one tool on an external server."""

    tool: str = Field(min_length=1, max_length=200)
    arguments: dict[str, Any] = Field(default_factory=dict)


class McpCallOut(BaseModel):
    """Raw MCP tool result."""

    content: list[dict[str, Any]]
    is_error: bool


class McpConnectionOut(BaseModel):
    """How to connect an MCP client (e.g. Claude Code / Claude Desktop) to RAGForge."""

    url: str
    claude_code_command: str
    claude_desktop_config: dict[str, Any]
