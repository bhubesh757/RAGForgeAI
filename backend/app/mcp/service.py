"""External MCP server registry (project-scoped): CRUD, tool refresh and tool calls."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.db.base import utcnow
from app.db.models import McpServer, User
from app.mcp.client import McpCallResult, McpClient, McpToolInfo
from app.mcp.schemas import McpServerCreate, McpServerUpdate
from app.mcp.ssrf import check_url_allowed
from app.projects.access import get_accessible_project
from app.secrets.service import resolve_secret_value

_BEARER = "Bearer "
_AUTHORIZATION = "authorization"


class McpServerDisabledError(AppError):
    """The MCP server is disabled."""

    status_code = 409
    code = "mcp_server_disabled"


async def get_project_server(
    session: AsyncSession, project_id: uuid.UUID, server_id: uuid.UUID
) -> McpServer:
    """A server inside ``project_id`` (caller checked access) or 404."""
    server = await session.scalar(
        select(McpServer).where(McpServer.id == server_id, McpServer.project_id == project_id)
    )
    if server is None:
        raise NotFoundError("MCP server not found")
    return server


async def _get(
    session: AsyncSession, user: User, project_id: uuid.UUID, server_id: uuid.UUID
) -> McpServer:
    project = await get_accessible_project(session, project_id, user)
    return await get_project_server(session, project.id, server_id)


async def _name_taken(
    session: AsyncSession, project_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None
) -> bool:
    statement = select(McpServer.id).where(
        McpServer.project_id == project_id, McpServer.name == name
    )
    if exclude is not None:
        statement = statement.where(McpServer.id != exclude)
    return (await session.scalar(statement)) is not None


async def request_headers(session: AsyncSession, server: McpServer) -> dict[str, str]:
    """Outbound headers: the credential secret (resolved now, never stored) if configured.

    For ``Authorization`` a bare token is sent as ``Bearer <token>``.
    """
    if not server.headers_credential:
        return {}
    value = await resolve_secret_value(session, server.project_id, server.headers_credential)
    if server.header_name.lower() == _AUTHORIZATION and " " not in value.strip():
        value = _BEARER + value.strip()
    return {server.header_name: value}


async def list_servers(session: AsyncSession, user: User, project_id: uuid.UUID) -> list[McpServer]:
    """Servers of a project, by name."""
    project = await get_accessible_project(session, project_id, user)
    result = await session.scalars(
        select(McpServer).where(McpServer.project_id == project.id).order_by(McpServer.name)
    )
    return list(result)


async def create_server(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    data: McpServerCreate,
    settings: Settings,
) -> McpServer:
    """Register a server (URL checked against the SSRF guard; no connection is made)."""
    project = await get_accessible_project(session, project_id, user)
    await check_url_allowed(data.url, settings)
    name = data.name.strip()
    if await _name_taken(session, project.id, name):
        raise ConflictError("An MCP server with this name already exists")
    server = McpServer(
        project_id=project.id,
        name=name,
        url=data.url,
        header_name=data.header_name,
        headers_credential=data.headers_credential,
        enabled=data.enabled,
        tools=[],
    )
    session.add(server)
    try:
        await session.flush()
    except IntegrityError:
        raise ConflictError("An MCP server with this name already exists") from None
    await session.refresh(server)
    return server


async def update_server(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    data: McpServerUpdate,
    settings: Settings,
) -> McpServer:
    """Update fields present in the request body."""
    server = await _get(session, user, project_id, server_id)
    fields = data.model_fields_set
    if data.name is not None:
        name = data.name.strip()
        if await _name_taken(session, server.project_id, name, exclude=server.id):
            raise ConflictError("An MCP server with this name already exists")
        server.name = name
    if data.url is not None and data.url != server.url:
        await check_url_allowed(data.url, settings)
        server.url = data.url
        server.tools = []
        server.last_refreshed_at = None
    if "headers_credential" in fields:
        server.headers_credential = data.headers_credential
    if data.header_name is not None:
        server.header_name = data.header_name
    if data.enabled is not None:
        server.enabled = data.enabled
    await session.flush()
    await session.refresh(server)
    return server


async def delete_server(
    session: AsyncSession, user: User, project_id: uuid.UUID, server_id: uuid.UUID
) -> None:
    """Remove a server registration."""
    server = await _get(session, user, project_id, server_id)
    await session.delete(server)
    await session.flush()


async def fetch_tools(
    server: McpServer, headers: dict[str, str], settings: Settings
) -> list[McpToolInfo]:
    """Connect and list the server's tools."""
    async with McpClient(server.url, settings, headers) as client:
        return await client.list_tools()


async def call_server_tool(
    server: McpServer,
    headers: dict[str, str],
    tool: str,
    arguments: dict[str, Any],
    settings: Settings,
) -> McpCallResult:
    """Connect and call one tool."""
    async with McpClient(server.url, settings, headers) as client:
        return await client.call_tool(tool, arguments)


async def refresh_tools(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    settings: Settings,
) -> McpServer:
    """Re-discover and cache the server's tools."""
    server = await _get(session, user, project_id, server_id)
    headers = await request_headers(session, server)
    tools = await fetch_tools(server, headers, settings)
    server.tools = [tool.as_json() for tool in tools]
    server.last_refreshed_at = utcnow()
    await session.flush()
    await session.refresh(server)
    return server


async def call_tool(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    tool: str,
    arguments: dict[str, Any],
    settings: Settings,
) -> McpCallResult:
    """Call a tool on an enabled server of the project."""
    server = await _get(session, user, project_id, server_id)
    if not server.enabled:
        raise McpServerDisabledError("This MCP server is disabled")
    headers = await request_headers(session, server)
    return await call_server_tool(server, headers, tool, arguments, settings)
