"""``POST {api_prefix}/mcp``: the RAGForge MCP endpoint (API key with the ``mcp`` scope)."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import AppSettings, DbSession
from app.api_keys.auth import McpApiKey
from app.db.session import get_session_factory
from app.deployments.urls import public_base_url
from app.mcp.server import (
    INVALID_REQUEST,
    MCP_PATH,
    PARSE_ERROR,
    error_response,
    handle_message,
)
from app.mcp.server_tools import ToolContext

router = APIRouter(tags=["mcp"])

_ALLOW = {"Allow": "POST"}


def _rpc_error(code: int, message: str, http_status: int = status.HTTP_400_BAD_REQUEST) -> Response:
    return JSONResponse(error_response(None, code, message), status_code=http_status)


@router.post(MCP_PATH)
async def mcp_endpoint(
    request: Request,
    session: DbSession,
    api_key: McpApiKey,
    settings: AppSettings,
    mcp_protocol_version: Annotated[str | None, Header()] = None,
) -> Response:
    """Streamable-HTTP MCP endpoint: one JSON-RPC message (or batch) per POST."""
    await session.commit()  # persist the key's last_used_at independently of tool work
    if mcp_protocol_version is not None and (
        mcp_protocol_version not in settings.mcp_protocol_versions
    ):
        return _rpc_error(
            INVALID_REQUEST, f"Unsupported MCP-Protocol-Version: {mcp_protocol_version[:40]}"
        )
    body = await request.body()
    if len(body) > settings.mcp_max_request_bytes:
        return _rpc_error(
            INVALID_REQUEST, "Request body too large", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
        )
    try:
        payload: Any = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _rpc_error(PARSE_ERROR, "Parse error")
    ctx = ToolContext(
        session=session,
        session_factory=get_session_factory(),
        settings=settings,
        project_id=api_key.project_id,
        base_url=public_base_url(request, settings),
    )
    if isinstance(payload, list):
        if not payload:
            return _rpc_error(INVALID_REQUEST, "Empty batch")
        responses = [r for m in payload if (r := await handle_message(m, ctx)) is not None]
        if not responses:
            return Response(status_code=status.HTTP_202_ACCEPTED)
        return JSONResponse(responses)
    response = await handle_message(payload, ctx)
    if response is None:
        return Response(status_code=status.HTTP_202_ACCEPTED)
    return JSONResponse(response)


@router.get(MCP_PATH, include_in_schema=False)
@router.delete(MCP_PATH, include_in_schema=False)
async def mcp_method_not_allowed() -> Response:
    """No server-initiated SSE stream and no sessions to terminate."""
    return Response(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, headers=_ALLOW)
