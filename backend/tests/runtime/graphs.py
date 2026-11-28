"""TEST-ONLY helpers to build flow graphs concisely."""

from typing import Any

from app.flows.schema import FlowEdge, FlowGraph, FlowNode


def node(node_id: str, node_type: str, **config: Any) -> FlowNode:
    """A node with config."""
    return FlowNode(id=node_id, type=node_type, config=config)


def edge(source: str, source_port: str, target: str, target_port: str) -> FlowEdge:
    """An edge with a derived id."""
    return FlowEdge(
        id=f"{source}.{source_port}-{target}.{target_port}",
        source=source,
        source_port=source_port,
        target=target,
        target_port=target_port,
    )


def graph(nodes: list[FlowNode], edges: list[FlowEdge]) -> FlowGraph:
    """A flow graph."""
    return FlowGraph(nodes=nodes, edges=edges)


def linear(*middle: tuple[str, str, dict[str, Any]]) -> FlowGraph:
    """``in -> middle... -> out`` connected through ``text`` ports."""
    nodes = [node("in", "core.input")]
    nodes += [node(node_id, node_type, **config) for node_id, node_type, config in middle]
    nodes.append(node("out", "core.output"))
    edges = []
    previous = "in"
    for node_id, _, _ in middle:
        edges.append(edge(previous, "text", node_id, "text"))
        previous = node_id
    edges.append(edge(previous, "text", "out", "value"))
    return graph(nodes, edges)
