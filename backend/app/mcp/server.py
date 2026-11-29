"""RAGForge as an MCP server: streamable-HTTP JSON-RPC 2.0 message handling.

Supported methods: ``initialize``, ``notifications/initialized`` (and any other
notification), ``ping``, ``tools/list`` and ``tools/call``. Responses are plain JSON
(no SSE streams are opened); the server is stateless, so no ``Mcp-Session-Id`` is issued.

Protocol errors use JSON-RPC error objects; tool failures are reported as a successful
result with ``isError: true`` so the calling model can see and react to them.
"""

import json
from typing import Any

from app.core.errors import AppError
from app.mcp.server_tools import SERVER_TOOLS, ToolContext
from app.observability.logging import get_logger

_logger = get_logger(__name__)

MCP_PATH = "/mcp"
SERVER_NAME = "ragforge"
SERVER_VERSION = "0.2.0"
JSONRPC_VERSION = "2.0"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

_INSTRUCTIONS = (
    "Tools for the RAGForge project that owns this API key: list and search knowledge "
    "bases, ask grounded questions (answers include citations), and run deployed flows."
)
_UNEXPECTED_TOOL_ERROR = "The tool failed unexpectedly"


class JsonRpcError(Exception):
    """A JSON-RPC protocol error returned to the client."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        """Create an error with a JSON-RPC ``code`` and client-safe ``message``."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def error_response(request_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    """A JSON-RPC error response object."""
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": JSONRPC_VERSION, "id": request_id, "error": error}


def negotiate_version(requested: Any, supported: list[str]) -> str:
    """Echo a supported requested version, else offer our latest (spec behaviour)."""
    if isinstance(requested, str) and requested in supported:
        return requested
    return supported[0]


def _text_result(payload: Any, max_chars: int, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2, default=str)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n…[truncated]"
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


async def _initialize(params: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    return {
        "protocolVersion": negotiate_version(
            params.get("protocolVersion"), ctx.settings.mcp_protocol_versions
        ),
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "title": "RAGForge", "version": SERVER_VERSION},
        "instructions": _INSTRUCTIONS,
    }


async def _tools_list(params: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    return {"tools": [tool.descriptor() for tool in SERVER_TOOLS.values()]}


async def _tools_call(params: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    name = params.get("name")
    arguments = params.get("arguments") or {}
    if not isinstance(name, str):
        raise JsonRpcError(INVALID_PARAMS, "tools/call requires a string 'name'")
    if not isinstance(arguments, dict):
        raise JsonRpcError(INVALID_PARAMS, "tools/call 'arguments' must be an object")
    tool = SERVER_TOOLS.get(name)
    if tool is None:
        raise JsonRpcError(INVALID_PARAMS, f"Unknown tool: {name}")
    max_chars = ctx.settings.mcp_tool_result_max_chars
    try:
        result = await tool.handler(ctx, tool.parse(arguments))
    except AppError as exc:
        await ctx.session.rollback()
        return _text_result(exc.message, max_chars, is_error=True)
    except Exception:
        await ctx.session.rollback()
        _logger.exception("mcp_tool_failed", tool=name, project_id=str(ctx.project_id))
        return _text_result(_UNEXPECTED_TOOL_ERROR, max_chars, is_error=True)
    await ctx.session.commit()
    return _text_result(result, max_chars)


async def _ping(params: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    return {}


_METHODS = {
    "initialize": _initialize,
    "ping": _ping,
    "tools/list": _tools_list,
    "tools/call": _tools_call,
}


async def handle_message(message: Any, ctx: ToolContext) -> dict[str, Any] | None:
    """Handle one JSON-RPC message; returns the response, or None for notifications and
    client responses (which need no reply)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != JSONRPC_VERSION:
        return error_response(None, INVALID_REQUEST, "Invalid JSON-RPC 2.0 message")
    method = message.get("method")
    has_id = "id" in message
    request_id = message.get("id")
    if method is None and has_id and ("result" in message or "error" in message):
        return None  # a response to a server->client request; we never send any
    if not isinstance(method, str):
        return error_response(request_id, INVALID_REQUEST, "'method' must be a string")
    if not has_id:
        return None  # notification (e.g. notifications/initialized): accepted, no reply
    if request_id is None or isinstance(request_id, bool) or not isinstance(request_id, str | int):
        return error_response(None, INVALID_REQUEST, "'id' must be a string or integer")
    params = message.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return error_response(request_id, INVALID_PARAMS, "'params' must be an object")
    handler = _METHODS.get(method)
    if handler is None:
        return error_response(request_id, METHOD_NOT_FOUND, f"Method not found: {method}")
    try:
        result = await handler(params, ctx)
    except JsonRpcError as exc:
        return error_response(request_id, exc.code, exc.message, exc.data)
    except Exception:
        _logger.exception("mcp_method_failed", method=method)
        return error_response(request_id, INTERNAL_ERROR, "Internal error")
    return {"jsonrpc": JSONRPC_VERSION, "id": request_id, "result": result}
