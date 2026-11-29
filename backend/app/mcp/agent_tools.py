"""MCP tools of registered external servers exposed to the Agent node (Contract T)."""

import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select

from app.core.config import Settings
from app.db.models import McpServer
from app.mcp.client import McpClient, McpToolInfo
from app.mcp.service import request_headers
from app.nodes.contract import NodeExecutionContext
from app.orchestration.tools import AgentTool

TOOL_NAME_MAX = 64
_UNSAFE = re.compile(r"[^a-zA-Z0-9_-]+")
_EMPTY_SCHEMA: dict[str, Any] = {"type": "object", "properties": {}}
_ERROR_PREFIX = "Error from MCP tool: "


def server_slug(name: str) -> str:
    """A tool-name-safe slug of a server name."""
    return _UNSAFE.sub("_", name.lower()).strip("_") or "server"


def agent_tool_name(server_name: str, tool_name: str, taken: set[str]) -> str:
    """``mcp_<server-slug>_<tool>`` limited to 64 safe chars and unique within ``taken``."""
    base = f"mcp_{server_slug(server_name)}_{_UNSAFE.sub('_', tool_name)}"[:TOOL_NAME_MAX]
    name = base
    counter = 2
    while name in taken:
        suffix = f"_{counter}"
        name = base[: TOOL_NAME_MAX - len(suffix)] + suffix
        counter += 1
    taken.add(name)
    return name


def _parameters(schema: dict[str, Any]) -> dict[str, Any]:
    if schema.get("type") != "object":
        return dict(_EMPTY_SCHEMA)
    return schema


def _tool_infos(server: McpServer) -> list[McpToolInfo]:
    return [
        McpToolInfo(
            name=str(raw.get("name")),
            description=str(raw.get("description") or ""),
            input_schema=raw.get("input_schema") or dict(_EMPTY_SCHEMA),
        )
        for raw in server.tools
        if isinstance(raw, dict) and raw.get("name")
    ]


def _make_call(
    url: str, headers: dict[str, str], tool: str, settings: Settings
) -> Callable[[dict[str, Any]], Awaitable[str]]:
    async def _call(arguments: dict[str, Any]) -> str:
        async with McpClient(url, settings, headers) as client:
            result = await client.call_tool(tool, arguments)
        text = result.text()[: settings.mcp_tool_result_max_chars]
        return _ERROR_PREFIX + text if result.is_error else text

    return _call


async def mcp_agent_tools(
    ctx: NodeExecutionContext, server_ids: list[uuid.UUID]
) -> list[AgentTool]:
    """Agent tools for the enabled servers in ``server_ids`` of the run's project.

    Uses each server's cached tool list (from refresh); a server never refreshed is
    queried live once. Credentials are resolved now and kept only in memory.
    """
    if not server_ids:
        return []
    async with ctx.session_factory() as session:
        servers = list(
            await session.scalars(
                select(McpServer)
                .where(
                    McpServer.project_id == ctx.project_id,
                    McpServer.id.in_(server_ids),
                    McpServer.enabled.is_(True),
                )
                .order_by(McpServer.name)
            )
        )
        resolved = [(server, await request_headers(session, server)) for server in servers]
        await session.commit()
    tools: list[AgentTool] = []
    taken: set[str] = set()
    for server, headers in resolved:
        infos = _tool_infos(server)
        if not infos:
            async with McpClient(server.url, ctx.settings, headers) as client:
                infos = await client.list_tools()
        for info in infos:
            description = info.description or f"Tool '{info.name}' on MCP server {server.name}"
            tools.append(
                AgentTool(
                    name=agent_tool_name(server.name, info.name, taken),
                    description=f"[{server.name}] {description}",
                    parameters=_parameters(info.input_schema),
                    call=_make_call(server.url, headers, info.name, ctx.settings),
                )
            )
    return tools
