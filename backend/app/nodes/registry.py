"""Node registry: the single lookup of node type id -> handler class."""

from collections.abc import Iterable
from functools import lru_cache

from app.nodes.contract import NodeDefinition, NodeHandler
from app.nodes.core import CORE_NODE_HANDLERS
from app.nodes.orchestration import ORCHESTRATION_NODE_HANDLERS
from app.nodes.rag import RAG_NODE_HANDLERS
from app.nodes.tools import TOOLS_NODE_HANDLERS


class DuplicateNodeTypeError(ValueError):
    """Two handlers declare the same node type id."""


class NodeRegistry:
    """Immutable mapping of node type ids to handler classes."""

    def __init__(self, handlers: Iterable[type[NodeHandler]]) -> None:
        """Register ``handlers``; raises DuplicateNodeTypeError on a repeated type id."""
        self._handlers: dict[str, type[NodeHandler]] = {}
        for handler in handlers:
            node_type = handler.definition.type
            if node_type in self._handlers:
                raise DuplicateNodeTypeError(f"Node type '{node_type}' is registered twice")
            self._handlers[node_type] = handler

    def get(self, node_type: str) -> type[NodeHandler] | None:
        """Return the handler class for ``node_type`` or None when unknown."""
        return self._handlers.get(node_type)

    def definitions(self) -> list[NodeDefinition]:
        """All definitions with ``config_schema`` generated from each config model."""
        return [
            handler.definition.model_copy(
                update={"config_schema": handler.config_model.model_json_schema()}
            )
            for handler in self._handlers.values()
        ]


@lru_cache(maxsize=1)
def get_node_registry() -> NodeRegistry:
    """The process-wide registry of core and RAG nodes."""
    return NodeRegistry(
        [
            *CORE_NODE_HANDLERS,
            *RAG_NODE_HANDLERS,
            *ORCHESTRATION_NODE_HANDLERS,
            *TOOLS_NODE_HANDLERS,
        ]
    )
