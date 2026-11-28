"""Graph compilation to a topological plan."""

import pytest

from app.runtime.compiler import GraphCompileError, compile_graph
from tests.runtime.fixtures import unit_registry
from tests.runtime.graphs import edge, graph, linear, node


def test_compiles_in_topological_order() -> None:
    flow = linear(
        ("a", "core.text_transform", {}), ("b", "core.text_transform", {"operation": "uppercase"})
    )
    compiled = compile_graph(flow, unit_registry())
    assert [n.node_id for n in compiled.nodes] == ["in", "a", "b", "out"]
    assert compiled.nodes[1].incoming == {"text": ("in", "text")}
    assert compiled.nodes[2].config.model_dump()["operation"] == "uppercase"


def test_order_is_independent_of_declaration_order() -> None:
    flow = graph(
        [node("out", "core.output"), node("t", "core.text_transform"), node("in", "core.input")],
        [edge("t", "text", "out", "value"), edge("in", "text", "t", "text")],
    )
    assert [n.node_id for n in compile_graph(flow, unit_registry()).nodes] == ["in", "t", "out"]


@pytest.mark.parametrize(
    "flow",
    [
        graph([node("x", "nope.type")], []),
        graph(
            [node("a", "core.text_transform"), node("b", "core.text_transform")],
            [edge("a", "text", "b", "text"), edge("b", "text", "a", "text")],
        ),
        graph([node("a", "core.condition", operator="regex")], []),
        graph([node("a", "core.input")], [edge("a", "text", "ghost", "text")]),
    ],
)
def test_compile_errors(flow: object) -> None:
    with pytest.raises(GraphCompileError):
        compile_graph(flow, unit_registry())  # type: ignore[arg-type]
