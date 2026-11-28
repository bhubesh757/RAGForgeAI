"""Core (non-RAG) node types owned by the runtime team."""

from app.nodes.contract import NodeHandler
from app.nodes.core.condition import ConditionNode
from app.nodes.core.input import InputNode
from app.nodes.core.output import OutputNode
from app.nodes.core.text_transform import TextTransformNode

CORE_NODE_HANDLERS: list[type[NodeHandler]] = [
    InputNode,
    OutputNode,
    TextTransformNode,
    ConditionNode,
]

__all__ = ["CORE_NODE_HANDLERS"]
