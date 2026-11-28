"""Compiles a validated :class:`FlowGraph` into an executable, topologically ordered plan."""

from dataclasses import dataclass

from app.flows.schema import FlowGraph
from app.flows.topology import topological_order
from app.flows.validation import parse_node_config
from app.nodes.contract import NodeConfig, NodeDefinition, NodeHandler
from app.nodes.registry import NodeRegistry


class GraphCompileError(Exception):
    """The graph cannot be executed (e.g. a node type was removed after validation)."""


@dataclass(frozen=True)
class CompiledNode:
    """One executable node with its parsed config and input wiring."""

    node_id: str
    handler: NodeHandler
    config: NodeConfig
    incoming: dict[str, tuple[str, str]]
    """Input port name -> (source node id, source output port)."""

    @property
    def definition(self) -> NodeDefinition:
        """The node type's static definition."""
        return self.handler.definition


@dataclass(frozen=True)
class CompiledGraph:
    """Nodes in a deterministic topological execution order."""

    nodes: list[CompiledNode]


def compile_graph(graph: FlowGraph, registry: NodeRegistry) -> CompiledGraph:
    """Resolve handlers, parse configs and order nodes; raises GraphCompileError."""
    node_ids = [node.id for node in graph.nodes]
    if len(set(node_ids)) != len(node_ids):
        raise GraphCompileError("Duplicate node ids")
    ordered, unresolved = topological_order(
        node_ids, ((edge.source, edge.target) for edge in graph.edges)
    )
    if unresolved:
        raise GraphCompileError("The graph contains a cycle")
    incoming: dict[str, dict[str, tuple[str, str]]] = {node_id: {} for node_id in node_ids}
    for edge in graph.edges:
        if edge.target not in incoming or edge.source not in incoming:
            raise GraphCompileError(f"Edge '{edge.id}' references a missing node")
        incoming[edge.target][edge.target_port] = (edge.source, edge.source_port)
    nodes_by_id = {node.id: node for node in graph.nodes}
    compiled: list[CompiledNode] = []
    for node_id in ordered:
        node = nodes_by_id[node_id]
        handler_cls = registry.get(node.type)
        if handler_cls is None:
            raise GraphCompileError(f"Node '{node_id}' has unknown type '{node.type}'")
        config, issues = parse_node_config(node, handler_cls)
        if config is None:
            raise GraphCompileError(issues[0].message if issues else "Invalid node config")
        compiled.append(
            CompiledNode(
                node_id=node_id, handler=handler_cls(), config=config, incoming=incoming[node_id]
            )
        )
    return CompiledGraph(nodes=compiled)
