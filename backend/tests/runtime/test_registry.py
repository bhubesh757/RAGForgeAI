"""Node registry behavior."""

import pytest

from app.nodes.core import CORE_NODE_HANDLERS
from app.nodes.core.input import InputNode
from app.nodes.registry import DuplicateNodeTypeError, NodeRegistry


def test_duplicate_type_ids_raise() -> None:
    with pytest.raises(DuplicateNodeTypeError):
        NodeRegistry([InputNode, InputNode])


def test_definitions_include_json_schema() -> None:
    registry = NodeRegistry(CORE_NODE_HANDLERS)
    definitions = {d.type: d for d in registry.definitions()}
    assert set(definitions) == {
        "core.input",
        "core.output",
        "core.text_transform",
        "core.condition",
    }
    condition_schema = definitions["core.condition"].config_schema
    assert condition_schema["type"] == "object"
    assert "operator" in condition_schema["properties"]
    assert registry.get("core.input") is InputNode
    assert registry.get("missing.type") is None


def test_process_registry_contains_core_and_rag_nodes() -> None:
    from app.nodes.registry import get_node_registry

    types = {d.type for d in get_node_registry().definitions()}
    assert {"core.input", "core.output", "core.text_transform", "core.condition"} <= types
    assert {"rag.knowledge_base", "rag.retriever", "rag.prompt_template", "rag.llm"} <= types
