"""Routes for external MCP servers and the RAGForge MCP connection info (user auth)."""

import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.deployments.urls import api_url, public_base_url
from app.mcp import service
from app.mcp.schemas import (
    McpCallOut,
    McpCallRequest,
    McpConnectionOut,
    McpRefreshOut,
    McpServerCreate,
    McpServerList,
    McpServerOut,
    McpServerUpdate,
    McpToolOut,
)
from app.mcp.server import MCP_PATH, SERVER_NAME
from app.projects.access import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}", tags=["mcp"])

API_KEY_PLACEHOLDER = "rfk_YOUR_API_KEY"  # placeholder shown in instructions


@router.get("/mcp/connection", response_model=McpConnectionOut)
async def mcp_connection(
    project_id: uuid.UUID,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> McpConnectionOut:
    """Connection details for MCP clients (use an API key with the ``mcp`` scope)."""
    await get_accessible_project(session, project_id, user)
    url = api_url(public_base_url(request, settings), settings, MCP_PATH)
    header = f"Authorization: Bearer {API_KEY_PLACEHOLDER}"
    return McpConnectionOut(
        url=url,
        claude_code_command=(
            f'claude mcp add --transport http {SERVER_NAME} {url} --header "{header}"'
        ),
        claude_desktop_config={
            "mcpServers": {
                SERVER_NAME: {
                    "command": "npx",
                    "args": ["-y", "mcp-remote", url, "--header", header],
                }
            }
        },
    )


@router.get("/mcp-servers", response_model=McpServerList)
async def list_servers(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> McpServerList:
    """List registered external MCP servers."""
    servers = await service.list_servers(session, user, project_id)
    return McpServerList(items=[McpServerOut.model_validate(server) for server in servers])


@router.post("/mcp-servers", response_model=McpServerOut, status_code=status.HTTP_201_CREATED)
async def create_server(
    project_id: uuid.UUID,
    body: McpServerCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> McpServerOut:
    """Register an external MCP server (call refresh to discover its tools)."""
    server = await service.create_server(session, user, project_id, body, settings)
    await session.commit()
    return McpServerOut.model_validate(server)


@router.patch("/mcp-servers/{server_id}", response_model=McpServerOut)
async def update_server(
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    body: McpServerUpdate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> McpServerOut:
    """Update a server registration."""
    server = await service.update_server(session, user, project_id, server_id, body, settings)
    await session.commit()
    return McpServerOut.model_validate(server)


@router.delete("/mcp-servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_server(
    project_id: uuid.UUID, server_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Remove a server registration."""
    await service.delete_server(session, user, project_id, server_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/mcp-servers/{server_id}/refresh", response_model=McpRefreshOut)
async def refresh_server(
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> McpRefreshOut:
    """Connect to the server and cache its tool list."""
    server = await service.refresh_tools(session, user, project_id, server_id, settings)
    await session.commit()
    return McpRefreshOut(tools=[McpToolOut.model_validate(tool) for tool in server.tools])


@router.post("/mcp-servers/{server_id}/call", response_model=McpCallOut)
async def call_server_tool(
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    body: McpCallRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> McpCallOut:
    """Call one tool on the server (for testing from the UI)."""
    result = await service.call_tool(
        session, user, project_id, server_id, body.tool, body.arguments, settings
    )
    await session.commit()
    return McpCallOut(content=result.content, is_error=result.is_error)
