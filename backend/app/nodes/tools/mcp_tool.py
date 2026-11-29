"""``tools.mcp_tool``: calls one tool on a registered external MCP server."""

import json
import uuid
from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import AppError, NotFoundError
from app.mcp.service import call_server_tool, get_project_server, request_headers
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeResult,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
)

MCP_TOOL_NODE_TYPE = "tools.mcp_tool"
INPUT_PLACEHOLDER = "{{input}}"


class McpToolError(AppError):
    """The MCP tool reported a failure (``isError``)."""

    status_code = 502
    code = "mcp_tool_error"


class McpToolConfig(NodeConfig):
    """Which server/tool to call and with which arguments."""

    server_id: uuid.UUID = Field(description="Registered MCP server in this project")
    tool: str = Field(min_length=1, max_length=200, description="Tool name on that server")
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description="Tool arguments (JSON object); string values may contain {{input}}",
    )


def input_text(value: Any) -> str:
    """Text form of the node input (answers/retrievals use their text when present)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("text"), str):
        return str(value["text"])
    return json.dumps(value, default=str)


def render_arguments(value: Any, text: str) -> Any:
    """Replace ``{{input}}`` in every string value (nested objects and lists included)."""
    if isinstance(value, str):
        return value.replace(INPUT_PLACEHOLDER, text)
    if isinstance(value, dict):
        return {key: render_arguments(item, text) for key, item in value.items()}
    if isinstance(value, list):
        return [render_arguments(item, text) for item in value]
    return value


class McpToolNode(NodeHandler):
    """Calls an MCP tool; outputs its text content and the raw result."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=MCP_TOOL_NODE_TYPE,
        display_name="MCP Tool",
        category=NodeCategory.TOOLS,
        description="Call a tool on a registered MCP server. Use {{input}} in arguments.",
        inputs=[PortSpec(name="input", type=PortType.ANY, label="Input", required=False)],
        outputs=[
            PortSpec(name="text", type=PortType.TEXT, label="Text"),
            PortSpec(name="result", type=PortType.ANY, label="Result"),
        ],
    )
    config_model: ClassVar[type[NodeConfig]] = McpToolConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """The server must exist in the project."""
        assert isinstance(config, McpToolConfig)  # noqa: S101
        try:
            await get_project_server(ctx.session, ctx.project_id, config.server_id)
        except NotFoundError:
            return [
                ValidationIssue(
                    code="mcp_server_not_found",
                    message="The selected MCP server does not exist in this project",
                    field="server_id",
                )
            ]
        return []

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Resolve credentials, call the tool and fail the node on a tool error."""
        assert isinstance(config, McpToolConfig)  # noqa: S101
        async with ctx.session_factory() as session:
            server = await get_project_server(session, ctx.project_id, config.server_id)
            headers = await request_headers(session, server)
            await session.commit()
        if not server.enabled:
            raise McpToolError("The MCP server is disabled")
        arguments = render_arguments(config.arguments, input_text(inputs.get("input")))
        await ctx.emit_log("info", f"Calling MCP tool '{config.tool}' on {server.name}")
        result = await call_server_tool(server, headers, config.tool, arguments, ctx.settings)
        text = result.text()[: ctx.settings.mcp_tool_result_max_chars]
        if result.is_error:
            raise McpToolError(f"MCP tool '{config.tool}' failed: {text[:500]}")
        return NodeResult(
            outputs={
                "text": text,
                "result": {"content": result.content, "is_error": result.is_error},
            }
        )
