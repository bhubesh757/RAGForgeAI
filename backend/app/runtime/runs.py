"""Run creation: validate, persist the queued run + first event, and enqueue execution."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import Run, RunSource, RunStatus
from app.flows.schema import FlowGraph
from app.flows.validation import parse_node_config, raise_if_invalid, validate_graph
from app.jobs.contract import JobKind
from app.jobs.queue import enqueue_job
from app.nodes.contract import ValidationContext, ValidationIssue
from app.nodes.core.input import INPUT_NODE_TYPE, InputConfig
from app.nodes.registry import NodeRegistry, get_node_registry
from app.runtime.events import RunEventType
from app.runtime.recorder import RunEventRecorder


def run_input_issues(
    graph: FlowGraph, inputs: dict[str, str], registry: NodeRegistry
) -> list[ValidationIssue]:
    """Check that inputs target Input nodes and every Input node gets a value."""
    input_nodes = {node.id: node for node in graph.nodes if node.type == INPUT_NODE_TYPE}
    issues = [
        ValidationIssue(
            code="unknown_run_input",
            message=f"'{key}' is not an Input node of this flow",
            field=f"inputs.{key}",
        )
        for key in inputs
        if key not in input_nodes
    ]
    handler = registry.get(INPUT_NODE_TYPE)
    for node_id, node in input_nodes.items():
        if node_id in inputs or handler is None:
            continue
        config, _ = parse_node_config(node, handler)
        if isinstance(config, InputConfig) and config.default_value is None:
            issues.append(
                ValidationIssue(
                    code="missing_run_input",
                    message=f"Provide a value for input '{config.name}' ({node_id})",
                    node_id=node_id,
                    field=f"inputs.{node_id}",
                )
            )
    return issues


async def create_run(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    graph: FlowGraph,
    inputs: dict[str, str],
    source: RunSource,
    flow_id: uuid.UUID | None,
    flow_version: int | None,
    user_id: uuid.UUID | None,
    settings: Settings,
    registry: NodeRegistry | None = None,
) -> Run:
    """Validate ``graph`` + ``inputs``, insert a queued run, its ``run.queued`` event and
    an ``execute_run`` job in the caller's transaction (raises ValidationFailedError)."""
    registry = registry or get_node_registry()
    issues = await validate_graph(
        graph,
        registry=registry,
        settings=settings,
        context=ValidationContext(project_id=project_id, session=session, settings=settings),
    )
    raise_if_invalid([*issues, *run_input_issues(graph, inputs, registry)])
    run = Run(
        project_id=project_id,
        flow_id=flow_id,
        flow_version=flow_version,
        source=source,
        status=RunStatus.QUEUED,
        graph_snapshot=graph.model_dump(mode="json"),
        inputs=dict(inputs),
        metrics={},
        cancel_requested=False,
        created_by=user_id,
    )
    session.add(run)
    await session.flush()
    RunEventRecorder(run.id, 1).add(session, RunEventType.RUN_QUEUED, status=RunStatus.QUEUED.value)
    await enqueue_job(session, JobKind.EXECUTE_RUN, {"run_id": str(run.id)}, project_id)
    await session.flush()
    await session.refresh(run)
    return run
