"""SSRF guard for outbound MCP client requests.

Delegates to :mod:`app.core.net_guard`. Differences kept for MCP: failures raise
``McpUrlNotAllowedError`` (422, ``mcp_url_not_allowed``) and private networks are allowed
when ``settings.mcp_allow_private_networks`` is set (default only outside production).
Redirects are never followed by the MCP client. (DNS rebinding between this check and the
connection remains a residual risk; restrict egress at the network layer as well.)
"""

from app.core import net_guard
from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.core.net_guard import ALLOWED_SCHEMES, IPAddress, is_public_address

__all__ = [
    "ALLOWED_SCHEMES",
    "IPAddress",
    "McpUrlNotAllowedError",
    "check_url_allowed",
    "is_public_address",
    "resolve_host",
]


class McpUrlNotAllowedError(ValidationFailedError):
    """The MCP server URL is not an allowed outbound target."""

    code = "mcp_url_not_allowed"


async def resolve_host(host: str, port: int) -> list[str]:
    """Resolve ``host`` to IP address strings (monkeypatched in tests)."""
    return await net_guard.resolve_host(host, port)


async def check_url_allowed(url: str, settings: Settings) -> None:
    """Raise McpUrlNotAllowedError (422) when ``url`` is not a permitted MCP target."""
    await net_guard.validate_url(
        url,
        subject="The MCP server URL",
        allow_private=settings.mcp_allow_private_networks,
        resolver=resolve_host,  # looked up at call time so tests can monkeypatch it
        error_cls=McpUrlNotAllowedError,
    )
