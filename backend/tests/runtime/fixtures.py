"""TEST-ONLY fixtures shared by runtime/flows/playground tests."""

from collections.abc import Iterator

import pytest

import app.nodes.registry as registry_module
from app.nodes.core import CORE_NODE_HANDLERS
from app.nodes.registry import NodeRegistry
from tests.runtime.fakes import FAKE_RAG_NODE_HANDLERS, TEST_NODE_HANDLERS


def unit_registry() -> NodeRegistry:
    """Core + test + fake RAG nodes, built without touching the process registry."""
    return NodeRegistry([*CORE_NODE_HANDLERS, *TEST_NODE_HANDLERS, *FAKE_RAG_NODE_HANDLERS])


@pytest.fixture
def fake_registry(monkeypatch: pytest.MonkeyPatch) -> Iterator[NodeRegistry]:
    """Swap the process registry's RAG handlers for fakes + test nodes for one test."""
    monkeypatch.setattr(
        registry_module, "RAG_NODE_HANDLERS", [*FAKE_RAG_NODE_HANDLERS, *TEST_NODE_HANDLERS]
    )
    registry_module.get_node_registry.cache_clear()
    yield registry_module.get_node_registry()
    registry_module.get_node_registry.cache_clear()
