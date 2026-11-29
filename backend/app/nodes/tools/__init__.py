"""Tool nodes (category ``tools``)."""

from app.nodes.contract import NodeHandler
from app.nodes.tools.mcp_tool import McpToolNode

TOOLS_NODE_HANDLERS: list[type[NodeHandler]] = [McpToolNode]

__all__ = ["TOOLS_NODE_HANDLERS", "McpToolNode"]
