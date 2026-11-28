"""Flow graph validation producing actionable :class:`ValidationIssue` findings."""

from collections import Counter
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.flows.schema import FlowEdge, FlowGraph, FlowNode
from app.flows.topology import topological_order
from app.nodes.contract import (
    NodeConfig,
    NodeHandler,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)
from app.nodes.core.input import INPUT_NODE_TYPE
from app.nodes.core.output import OUTPUT_NODE_TYPE
from app.nodes.registry import NodeRegistry


@dataclass
class _GraphIndex:
    """Lookup tables for the nodes of a graph whose type is known."""

    handlers: dict[str, type[NodeHandler]] = field(default_factory=dict)
    node_ids: list[str] = field(default_factory=list)


def has_errors(issues: list[ValidationIssue]) -> bool:
    """True when any issue blocks execution."""
    return any(issue.severity is ValidationSeverity.ERROR for issue in issues)


def parse_node_config(
    node: FlowNode, handler: type[NodeHandler]
) -> tuple[NodeConfig | None, list[ValidationIssue]]:
    """Validate ``node.config`` against the handler's config model."""
    try:
        return handler.config_model.model_validate(node.config), []
    except ValidationError as exc:
        return None, [
            ValidationIssue(
                code="invalid_config",
                message=f"{node.id}: {error['msg']}",
                node_id=node.id,
                field=".".join(str(part) for part in error["loc"]) or None,
            )
            for error in exc.errors()
        ]


def _index_nodes(
    graph: FlowGraph, registry: NodeRegistry
) -> tuple[_GraphIndex, list[ValidationIssue]]:
    issues: list[ValidationIssue] = []
    index = _GraphIndex()
    for node_id, count in Counter(node.id for node in graph.nodes).items():
        if count > 1:
            issues.append(
                ValidationIssue(
                    code="duplicate_node_id",
                    message=f"Node id '{node_id}' is used by {count} nodes; ids must be unique",
                    node_id=node_id,
                )
            )
    for node in graph.nodes:
        if node.id in index.handlers or node.id in index.node_ids:
            continue
        index.node_ids.append(node.id)
        handler = registry.get(node.type)
        if handler is None:
            issues.append(
                ValidationIssue(
                    code="unknown_node_type",
                    message=f"Node '{node.id}' has unknown type '{node.type}'",
                    node_id=node.id,
                    field="type",
                )
            )
        else:
            index.handlers[node.id] = handler
    return index, issues


def _port(ports: list[PortSpec], name: str) -> PortSpec | None:
    return next((port for port in ports if port.name == name), None)


def _validate_edge(
    edge: FlowEdge, index: _GraphIndex, connected_inputs: Counter[tuple[str, str]]
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for endpoint in (edge.source, edge.target):
        if endpoint not in index.node_ids:
            issues.append(
                ValidationIssue(
                    code="edge_unknown_node",
                    message=f"Edge '{edge.id}' references missing node '{endpoint}'",
                    edge_id=edge.id,
                )
            )
    source_handler = index.handlers.get(edge.source)
    target_handler = index.handlers.get(edge.target)
    if issues or source_handler is None or target_handler is None:
        return issues
    source_port = _port(source_handler.definition.outputs, edge.source_port)
    target_port = _port(target_handler.definition.inputs, edge.target_port)
    if source_port is None:
        issues.append(
            ValidationIssue(
                code="edge_unknown_port",
                message=f"Node '{edge.source}' has no output port '{edge.source_port}'",
                edge_id=edge.id,
                node_id=edge.source,
            )
        )
    if target_port is None:
        issues.append(
            ValidationIssue(
                code="edge_unknown_port",
                message=f"Node '{edge.target}' has no input port '{edge.target_port}'",
                edge_id=edge.id,
                node_id=edge.target,
            )
        )
    if source_port is None or target_port is None:
        return issues
    if target_port.type is not PortType.ANY and source_port.type is not target_port.type:
        issues.append(
            ValidationIssue(
                code="incompatible_port_types",
                message=(
                    f"Cannot connect {edge.source}.{edge.source_port} ({source_port.type}) to "
                    f"{edge.target}.{edge.target_port} ({target_port.type})"
                ),
                edge_id=edge.id,
                node_id=edge.target,
            )
        )
    connected_inputs[(edge.target, edge.target_port)] += 1
    return issues


def _validate_edges(
    graph: FlowGraph, index: _GraphIndex
) -> tuple[list[ValidationIssue], Counter[tuple[str, str]]]:
    issues: list[ValidationIssue] = []
    connected: Counter[tuple[str, str]] = Counter()
    for edge_id, count in Counter(edge.id for edge in graph.edges).items():
        if count > 1:
            issues.append(
                ValidationIssue(
                    code="duplicate_edge_id",
                    message=f"Edge id '{edge_id}' is used {count} times",
                    edge_id=edge_id,
                )
            )
    for edge in graph.edges:
        issues.extend(_validate_edge(edge, index, connected))
    for (node_id, port), count in connected.items():
        if count > 1:
            issues.append(
                ValidationIssue(
                    code="multiple_edges_into_port",
                    message=f"Input '{port}' of node '{node_id}' has {count} incoming edges; "
                    "an input accepts one edge",
                    node_id=node_id,
                    field=port,
                )
            )
    return issues, connected


def _missing_inputs(
    index: _GraphIndex, connected: Counter[tuple[str, str]]
) -> list[ValidationIssue]:
    return [
        ValidationIssue(
            code="missing_required_input",
            message=f"Node '{node_id}' requires a connection to its '{port.name}' input",
            node_id=node_id,
            field=port.name,
        )
        for node_id, handler in index.handlers.items()
        for port in handler.definition.inputs
        if port.required and connected[(node_id, port.name)] == 0
    ]


def _cycles(graph: FlowGraph, index: _GraphIndex) -> list[ValidationIssue]:
    _, unresolved = topological_order(
        index.node_ids, ((edge.source, edge.target) for edge in graph.edges)
    )
    if not unresolved:
        return []
    return [
        ValidationIssue(
            code="cycle_detected",
            message="The flow contains a cycle involving: " + ", ".join(unresolved),
            node_id=unresolved[0],
        )
    ]


def _io_warnings(graph: FlowGraph) -> list[ValidationIssue]:
    types = {node.type for node in graph.nodes}
    warnings: list[ValidationIssue] = []
    if INPUT_NODE_TYPE not in types:
        warnings.append(
            ValidationIssue(
                code="no_input_node",
                message="The flow has no Input node, so it cannot receive run inputs",
                severity=ValidationSeverity.WARNING,
            )
        )
    if OUTPUT_NODE_TYPE not in types:
        warnings.append(
            ValidationIssue(
                code="no_output_node",
                message="The flow has no Output node, so runs will produce no outputs",
                severity=ValidationSeverity.WARNING,
            )
        )
    return warnings


async def validate_graph(
    graph: FlowGraph,
    *,
    registry: NodeRegistry,
    settings: Settings,
    context: ValidationContext | None,
) -> list[ValidationIssue]:
    """Validate structure, typing, configs and (when ``context`` is given) semantics.

    Node-specific ``validate()`` hooks (e.g. "knowledge base exists in this project") run
    only when a ``context`` is supplied and the node's config is valid.
    """
    if len(graph.nodes) > settings.max_flow_nodes:
        return [
            ValidationIssue(
                code="too_many_nodes",
                message=f"A flow may contain at most {settings.max_flow_nodes} nodes "
                f"(found {len(graph.nodes)})",
            )
        ]
    if not graph.nodes:
        return [ValidationIssue(code="empty_graph", message="Add at least one node to the flow")]
    index, issues = _index_nodes(graph, registry)
    edge_issues, connected = _validate_edges(graph, index)
    issues.extend(edge_issues)
    issues.extend(_missing_inputs(index, connected))
    issues.extend(_cycles(graph, index))
    nodes_by_id = {node.id: node for node in graph.nodes}
    for node_id, handler in index.handlers.items():
        config, config_issues = parse_node_config(nodes_by_id[node_id], handler)
        issues.extend(config_issues)
        if config is not None and context is not None:
            for issue in await handler().validate(context, config):
                issues.append(
                    issue if issue.node_id else issue.model_copy(update={"node_id": node_id})
                )
    issues.extend(_io_warnings(graph))
    return issues


def raise_if_invalid(issues: list[ValidationIssue]) -> None:
    """Raise a 422 ``validation_failed`` carrying every issue when any is an error."""
    if has_errors(issues):
        raise ValidationFailedError(
            "The flow is invalid",
            details={"issues": [issue.model_dump(mode="json") for issue in issues]},
        )
