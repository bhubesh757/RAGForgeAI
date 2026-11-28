"""Graph validation: one test per rule, asserting actionable issue codes."""

import uuid
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.flows.schema import FlowGraph
from app.flows.validation import has_errors, validate_graph
from app.nodes.contract import ValidationContext, ValidationIssue, ValidationSeverity
from tests.runtime.fixtures import unit_registry
from tests.runtime.graphs import edge, graph, linear, node


async def _validate(
    flow: FlowGraph, settings: Settings, *, semantic: bool = False
) -> list[ValidationIssue]:
    context = (
        ValidationContext(
            project_id=uuid.uuid4(), session=cast(AsyncSession, None), settings=settings
        )
        if semantic
        else None
    )
    return await validate_graph(flow, registry=unit_registry(), settings=settings, context=context)


def _codes(issues: list[ValidationIssue]) -> set[str]:
    return {issue.code for issue in issues}


async def test_valid_linear_flow_has_no_issues(settings: Settings) -> None:
    issues = await _validate(linear(("t", "core.text_transform", {})), settings)
    assert issues == []
    assert not has_errors(issues)


async def test_empty_graph(settings: Settings) -> None:
    assert _codes(await _validate(FlowGraph(), settings)) == {"empty_graph"}


async def test_unknown_node_type(settings: Settings) -> None:
    issues = await _validate(
        graph([node("in", "core.input"), node("x", "acme.nope")], []), settings
    )
    issue = next(i for i in issues if i.code == "unknown_node_type")
    assert issue.node_id == "x"
    assert issue.field == "type"


async def test_duplicate_node_ids(settings: Settings) -> None:
    flow = graph([node("a", "core.input"), node("a", "core.input"), node("o", "core.output")], [])
    assert "duplicate_node_id" in _codes(await _validate(flow, settings))


async def test_duplicate_edge_ids(settings: Settings) -> None:
    flow = linear()
    flow.edges.append(flow.edges[0])
    assert "duplicate_edge_id" in _codes(await _validate(flow, settings))


async def test_edge_to_missing_node(settings: Settings) -> None:
    flow = linear()
    flow.edges.append(edge("in", "text", "ghost", "text"))
    issue = next(i for i in await _validate(flow, settings) if i.code == "edge_unknown_node")
    assert issue.edge_id == "in.text-ghost.text"


async def test_edge_to_missing_port(settings: Settings) -> None:
    flow = graph(
        [node("in", "core.input"), node("out", "core.output")],
        [edge("in", "nope", "out", "value"), edge("in", "text", "out", "missing")],
    )
    issues = [i for i in await _validate(flow, settings) if i.code == "edge_unknown_port"]
    assert {i.node_id for i in issues} == {"in", "out"}


async def test_incompatible_port_types(settings: Settings) -> None:
    flow = graph(
        [
            node("in", "core.input"),
            node("kb", "rag.knowledge_base", knowledge_base_id=str(uuid.uuid4())),
            node("t", "core.text_transform"),
            node("out", "core.output"),
        ],
        [edge("kb", "knowledge_base", "t", "text"), edge("t", "text", "out", "value")],
    )
    issues = await _validate(flow, settings)
    issue = next(i for i in issues if i.code == "incompatible_port_types")
    assert issue.node_id == "t"
    assert "knowledge_base" in issue.message


async def test_any_target_accepts_every_type(settings: Settings) -> None:
    flow = graph(
        [
            node("kb", "rag.knowledge_base", knowledge_base_id=str(uuid.uuid4())),
            node("out", "core.output"),
        ],
        [edge("kb", "knowledge_base", "out", "value")],
    )
    assert "incompatible_port_types" not in _codes(await _validate(flow, settings))


async def test_multiple_edges_into_one_input(settings: Settings) -> None:
    flow = graph(
        [node("a", "core.input"), node("b", "core.input"), node("out", "core.output")],
        [edge("a", "text", "out", "value"), edge("b", "text", "out", "value")],
    )
    issue = next(i for i in await _validate(flow, settings) if i.code == "multiple_edges_into_port")
    assert (issue.node_id, issue.field) == ("out", "value")


async def test_missing_required_input(settings: Settings) -> None:
    flow = graph(
        [node("in", "core.input"), node("t", "core.text_transform"), node("out", "core.output")],
        [edge("t", "text", "out", "value")],
    )
    issue = next(i for i in await _validate(flow, settings) if i.code == "missing_required_input")
    assert (issue.node_id, issue.field) == ("t", "text")


async def test_optional_input_may_be_unconnected(settings: Settings) -> None:
    flow = linear(("o", "test.optional", {}))
    assert await _validate(flow, settings) == []


async def test_cycle_detected(settings: Settings) -> None:
    flow = graph(
        [
            node("in", "core.input"),
            node("a", "test.optional"),
            node("b", "core.text_transform"),
            node("out", "core.output"),
        ],
        [
            edge("in", "text", "a", "text"),
            edge("a", "text", "b", "text"),
            edge("b", "text", "a", "extra"),
            edge("b", "text", "out", "value"),
        ],
    )
    issue = next(i for i in await _validate(flow, settings) if i.code == "cycle_detected")
    assert "a" in issue.message
    assert "b" in issue.message


async def test_invalid_config_reports_field(settings: Settings) -> None:
    flow = linear(("c", "core.text_transform", {"operation": "explode"}))
    issue = next(i for i in await _validate(flow, settings) if i.code == "invalid_config")
    assert (issue.node_id, issue.field) == ("c", "operation")


async def test_unknown_config_key_rejected(settings: Settings) -> None:
    flow = linear(("c", "core.text_transform", {"surprise": 1}))
    issue = next(i for i in await _validate(flow, settings) if i.code == "invalid_config")
    assert issue.field == "surprise"


async def test_semantic_validation_runs_with_context(settings: Settings) -> None:
    flow = graph(
        [node("s", "test.semantic", ok=False), node("out", "core.output")],
        [edge("s", "text", "out", "value")],
    )
    assert "semantic_failure" not in _codes(await _validate(flow, settings))
    issues = await _validate(flow, settings, semantic=True)
    issue = next(i for i in issues if i.code == "semantic_failure")
    assert issue.node_id == "s"


async def test_missing_io_nodes_are_warnings(settings: Settings) -> None:
    flow = graph([node("t", "test.semantic")], [])
    issues = await _validate(flow, settings)
    assert _codes(issues) == {"no_input_node", "no_output_node"}
    assert all(i.severity is ValidationSeverity.WARNING for i in issues)
    assert not has_errors(issues)


async def test_max_flow_nodes(settings: Settings) -> None:
    small = settings.model_copy(update={"max_flow_nodes": 2})
    issues = await _validate(linear(("t", "core.text_transform", {})), small)
    assert _codes(issues) == {"too_many_nodes"}
