"""Orchestration node handlers (agent, LLM router, merge)."""

from app.nodes.contract import NodeHandler
from app.nodes.orchestration.agent import AgentNode
from app.nodes.orchestration.merge import MergeNode
from app.nodes.orchestration.router import RouterNode

ORCHESTRATION_NODE_HANDLERS: list[type[NodeHandler]] = [AgentNode, RouterNode, MergeNode]

__all__ = ["ORCHESTRATION_NODE_HANDLERS"]
