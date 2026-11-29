"""Minimal MCP client over streamable HTTP (JSON-RPC 2.0).

Flow: ``initialize`` -> ``notifications/initialized`` -> ``tools/list`` / ``tools/call``.
The ``Mcp-Session-Id`` header returned on initialize is echoed on later requests and the
negotiated ``MCP-Protocol-Version`` is sent after initialization. Responses may be
``application/json`` or ``text/event-stream``; bodies are capped at
``settings.mcp_client_max_response_bytes`` and every request is bounded by
``settings.mcp_client_timeout_seconds``. Redirects are not followed (SSRF guard).
"""

import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Self

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.mcp.ssrf import check_url_allowed
from app.observability.logging import get_logger

_logger = get_logger(__name__)

CLIENT_NAME = "ragforge"
CLIENT_VERSION = "0.2.0"
SESSION_HEADER = "Mcp-Session-Id"
PROTOCOL_HEADER = "MCP-Protocol-Version"
_ACCEPT = "application/json, text/event-stream"
_SSE_CONTENT_TYPE = "text/event-stream"


class McpClientError(AppError):
    """The external MCP server failed, misbehaved or was unreachable."""

    status_code = 502
    code = "mcp_server_error"


TransportFactory = Callable[[], httpx.AsyncBaseTransport | None]


def _default_transport() -> httpx.AsyncBaseTransport | None:
    return None


transport_factory: TransportFactory = _default_transport
"""Hook returning the httpx transport to use (tests substitute an in-process server)."""


@dataclass(frozen=True)
class McpToolInfo:
    """A tool advertised by an external server."""

    name: str
    description: str
    input_schema: dict[str, Any]

    def as_json(self) -> dict[str, Any]:
        """Serializable form stored on ``McpServer.tools``."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass(frozen=True)
class McpCallResult:
    """Result of ``tools/call``."""

    content: list[dict[str, Any]]
    is_error: bool
    structured_content: Any = None

    def text(self) -> str:
        """Concatenated text content (non-text items are summarized)."""
        parts: list[str] = []
        for item in self.content:
            if item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            else:
                parts.append(f"[{item.get('type', 'content')} content omitted]")
        if not parts and self.structured_content is not None:
            parts.append(json.dumps(self.structured_content))
        return "\n".join(parts)


@dataclass
class McpClient:
    """One MCP client session. Use as ``async with McpClient(...) as client``."""

    url: str
    settings: Settings
    headers: dict[str, str] = field(default_factory=dict)
    server_info: dict[str, Any] = field(default_factory=dict, init=False)
    _http: httpx.AsyncClient | None = field(default=None, init=False)
    _session_id: str | None = field(default=None, init=False)
    _protocol_version: str | None = field(default=None, init=False)
    _next_id: int = field(default=1, init=False)

    async def __aenter__(self) -> Self:
        """Check the URL against the SSRF guard, open HTTP and run the handshake."""
        await check_url_allowed(self.url, self.settings)
        self._http = httpx.AsyncClient(
            transport=transport_factory(),
            timeout=httpx.Timeout(self.settings.mcp_client_timeout_seconds),
            follow_redirects=False,
        )
        try:
            await self.initialize()
        except BaseException:
            await self._http.aclose()
            raise
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Terminate the session (best effort) and close HTTP."""
        if self._http is None:
            return
        if self._session_id:
            with suppress(httpx.HTTPError):
                await self._http.delete(self.url, headers=self._headers())
        await self._http.aclose()
        self._http = None

    def _headers(self) -> dict[str, str]:
        headers = {**self.headers, "Accept": _ACCEPT, "Content-Type": "application/json"}
        if self._session_id:
            headers[SESSION_HEADER] = self._session_id
        if self._protocol_version:
            headers[PROTOCOL_HEADER] = self._protocol_version
        return headers

    async def initialize(self) -> dict[str, Any]:
        """Negotiate the protocol version and send ``notifications/initialized``."""
        preferred = self.settings.mcp_protocol_versions[0]
        result = await self.request(
            "initialize",
            {
                "protocolVersion": preferred,
                "capabilities": {},
                "clientInfo": {"name": CLIENT_NAME, "version": CLIENT_VERSION},
            },
        )
        version = result.get("protocolVersion")
        if not isinstance(version, str) or version not in self.settings.mcp_protocol_versions:
            raise McpClientError(
                "The MCP server negotiated an unsupported protocol version",
                details={"protocol_version": str(version)},
            )
        self._protocol_version = version
        info = result.get("serverInfo")
        self.server_info = info if isinstance(info, dict) else {}
        await self.notify("notifications/initialized")
        return result

    async def list_tools(self) -> list[McpToolInfo]:
        """All tools (following ``nextCursor`` up to the configured page/tool caps)."""
        tools: list[McpToolInfo] = []
        cursor: str | None = None
        for _ in range(self.settings.mcp_client_max_list_pages):
            params: dict[str, Any] = {"cursor": cursor} if cursor else {}
            result = await self.request("tools/list", params)
            raw_tools = result.get("tools")
            if not isinstance(raw_tools, list):
                raise McpClientError("The MCP server returned an invalid tools list")
            for raw in raw_tools:
                if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
                    continue
                schema = raw.get("inputSchema")
                tools.append(
                    McpToolInfo(
                        name=raw["name"],
                        description=str(raw.get("description") or ""),
                        input_schema=schema
                        if isinstance(schema, dict)
                        else {"type": "object", "properties": {}},
                    )
                )
                if len(tools) >= self.settings.mcp_client_max_tools:
                    return tools
            next_cursor = result.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> McpCallResult:
        """Call a tool; a tool-level failure is returned with ``is_error=True``."""
        result = await self.request("tools/call", {"name": name, "arguments": arguments})
        content = result.get("content")
        if not isinstance(content, list):
            content = []
        return McpCallResult(
            content=[item for item in content if isinstance(item, dict)],
            is_error=bool(result.get("isError", False)),
            structured_content=result.get("structuredContent"),
        )

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send a JSON-RPC notification (no response expected)."""
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        await self._post(message, expect_id=None)

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC request and return its ``result`` (errors raise McpClientError)."""
        request_id = self._next_id
        self._next_id += 1
        message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        response = await self._post(message, expect_id=request_id)
        if response is None:
            raise McpClientError(f"The MCP server sent no response to '{method}'")
        error = response.get("error")
        if isinstance(error, dict):
            raise McpClientError(
                f"The MCP server returned an error for '{method}': "
                f"{str(error.get('message', 'unknown error'))[:500]}",
                details={"rpc_code": error.get("code")},
            )
        result = response.get("result")
        if not isinstance(result, dict):
            raise McpClientError(f"The MCP server returned an invalid result for '{method}'")
        return result

    async def _post(self, message: dict[str, Any], expect_id: int | None) -> dict[str, Any] | None:
        if self._http is None:
            raise McpClientError("The MCP client is not connected")
        try:
            async with self._http.stream(
                "POST", self.url, json=message, headers=self._headers()
            ) as response:
                if not response.is_success:
                    raise McpClientError(
                        f"The MCP server responded with HTTP {response.status_code}",
                        details={"status": response.status_code},
                    )
                session_id = response.headers.get(SESSION_HEADER)
                if session_id and message.get("method") == "initialize":
                    self._session_id = session_id
                if expect_id is None:
                    return None
                body = await self._read_capped(response)
                content_type = response.headers.get("content-type", "")
        except httpx.TimeoutException:
            raise McpClientError("The MCP server timed out") from None
        except httpx.HTTPError as exc:
            _logger.info("mcp_client_http_error", error=type(exc).__name__)
            raise McpClientError("The MCP server could not be reached") from None
        if _SSE_CONTENT_TYPE in content_type:
            return _find_response(_parse_sse(body), expect_id)
        try:
            parsed = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise McpClientError("The MCP server returned invalid JSON") from None
        messages = parsed if isinstance(parsed, list) else [parsed]
        return _find_response(messages, expect_id)

    async def _read_capped(self, response: httpx.Response) -> bytes:
        limit = self.settings.mcp_client_max_response_bytes
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > limit:
                raise McpClientError(
                    "The MCP server response exceeded the size limit", details={"limit": limit}
                )
            chunks.append(chunk)
        return b"".join(chunks)


def _parse_sse(body: bytes) -> list[Any]:
    """JSON payloads of the ``data:`` events in an SSE body."""
    messages: list[Any] = []
    text = body.decode("utf-8", errors="replace").replace("\r\n", "\n")
    for block in text.split("\n\n"):
        data_lines = [
            line[5:].removeprefix(" ") for line in block.split("\n") if line.startswith("data:")
        ]
        if not data_lines:
            continue
        try:
            messages.append(json.loads("\n".join(data_lines)))
        except json.JSONDecodeError:
            continue
    return messages


def _find_response(messages: list[Any], expect_id: int) -> dict[str, Any] | None:
    for message in messages:
        if (
            isinstance(message, dict)
            and message.get("id") == expect_id
            and ("result" in message or "error" in message)
        ):
            return message
    return None
