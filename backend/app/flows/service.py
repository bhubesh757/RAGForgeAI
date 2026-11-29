"""Flow CRUD, draft save, validation, versions and run submission (project-scoped)."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import Flow, FlowVersion, Run, RunSource, User
from app.flows.schema import FlowGraph
from app.flows.schemas import FlowCreate, FlowSummary, FlowUpdate, ValidationResult
from app.flows.validation import has_errors, raise_if_invalid, validate_graph
from app.nodes.contract import ValidationContext
from app.nodes.registry import get_node_registry
from app.observability.redaction import CREDENTIAL_REFERENCE_KEYS, is_secret_key
from app.projects.access import get_accessible_project
from app.runtime.runs import create_run
from app.secrets.credentials import is_valid_credential_reference


def _is_credential_reference(value: Any) -> bool:
    return is_valid_credential_reference(value)


def _find_secret_paths(value: Any, path: str) -> list[str]:
    """Return config paths whose key names a raw secret value (nested dicts/lists included)."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}"
            if key in CREDENTIAL_REFERENCE_KEYS and _is_credential_reference(item):
                continue  # a secret *name* (reference), not a value
            if isinstance(key, str) and (is_secret_key(key) or key in CREDENTIAL_REFERENCE_KEYS):
                found.append(child)
            else:
                found.extend(_find_secret_paths(item, child))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_secret_paths(item, f"{path}[{index}]"))
    return found


def _check_storable(graph: FlowGraph, settings: Settings) -> None:
    """Reject graphs that exceed size limits or embed raw secret values in node config.

    Flow JSON must only hold secret *references* (build.md §7/§8), so a raw secret is
    refused before it is ever persisted or echoed back.
    """
    if len(graph.nodes) > settings.max_flow_nodes:
        raise ValidationFailedError(
            f"A flow may contain at most {settings.max_flow_nodes} nodes",
            details={"field": "graph.nodes"},
        )
    secret_paths = [
        found
        for node in graph.nodes
        for found in _find_secret_paths(node.config, f"nodes.{node.id}.config")
    ]
    if secret_paths:
        raise ValidationFailedError(
            "Flow node configuration must not contain raw secret values; "
            "configure provider credentials on the server instead",
            details={"fields": secret_paths},
        )


async def _get_flow(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Flow:
    project = await get_accessible_project(session, project_id, user)
    statement = select(Flow).where(Flow.id == flow_id, Flow.project_id == project.id)
    if lock:
        statement = statement.with_for_update()
    flow = await session.scalar(statement)
    if flow is None:
        raise NotFoundError("Flow not found")
    return flow


async def list_flows(session: AsyncSession, user: User, project_id: uuid.UUID) -> list[FlowSummary]:
    """Flows in a project, most recently updated first."""
    project = await get_accessible_project(session, project_id, user)
    flows = await session.scalars(
        select(Flow).where(Flow.project_id == project.id).order_by(Flow.updated_at.desc(), Flow.id)
    )
    return [
        FlowSummary(
            id=flow.id,
            name=flow.name,
            description=flow.description,
            latest_version=flow.latest_version,
            node_count=len(flow.graph.get("nodes", [])),
            updated_at=flow.updated_at,
        )
        for flow in flows
    ]


async def create_flow(
    session: AsyncSession, user: User, project_id: uuid.UUID, data: FlowCreate, settings: Settings
) -> Flow:
    """Create a flow with an (unvalidated) draft graph."""
    project = await get_accessible_project(session, project_id, user)
    _check_storable(data.graph, settings)
    flow = Flow(
        project_id=project.id,
        name=data.name,
        description=data.description,
        graph=data.graph.model_dump(mode="json"),
        latest_version=0,
    )
    session.add(flow)
    await session.flush()
    await session.refresh(flow)
    return flow


async def get_flow(
    session: AsyncSession, user: User, project_id: uuid.UUID, flow_id: uuid.UUID
) -> Flow:
    """Load one flow visible to the caller."""
    return await _get_flow(session, user, project_id, flow_id)


async def update_flow(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    data: FlowUpdate,
    settings: Settings,
) -> Flow:
    """Save draft changes (drafts may be invalid; validation happens on version/run)."""
    flow = await _get_flow(session, user, project_id, flow_id)
    if data.name is not None:
        flow.name = data.name
    if data.description is not None:
        flow.description = data.description
    if data.graph is not None:
        _check_storable(data.graph, settings)
        flow.graph = data.graph.model_dump(mode="json")
    await session.flush()
    await session.refresh(flow)
    return flow


async def delete_flow(
    session: AsyncSession, user: User, project_id: uuid.UUID, flow_id: uuid.UUID
) -> None:
    """Delete a flow and its versions (runs keep their snapshot)."""
    flow = await _get_flow(session, user, project_id, flow_id)
    await session.delete(flow)
    await session.flush()


async def validate_flow(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    graph: FlowGraph | None,
    settings: Settings,
) -> ValidationResult:
    """Validate ``graph`` (or the saved draft) including semantic node checks."""
    flow = await _get_flow(session, user, project_id, flow_id)
    target = graph or FlowGraph.model_validate(flow.graph)
    issues = await validate_graph(
        target,
        registry=get_node_registry(),
        settings=settings,
        context=ValidationContext(project_id=flow.project_id, session=session, settings=settings),
    )
    return ValidationResult(valid=not has_errors(issues), issues=issues)


async def create_version(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    note: str,
    settings: Settings,
) -> FlowVersion:
    """Snapshot the draft as the next version; refuses invalid graphs (422)."""
    flow = await _get_flow(session, user, project_id, flow_id, lock=True)
    graph = FlowGraph.model_validate(flow.graph)
    raise_if_invalid(
        await validate_graph(
            graph,
            registry=get_node_registry(),
            settings=settings,
            context=ValidationContext(
                project_id=flow.project_id, session=session, settings=settings
            ),
        )
    )
    flow.latest_version += 1
    version = FlowVersion(
        flow_id=flow.id,
        version=flow.latest_version,
        graph=graph.model_dump(mode="json"),
        note=note,
        created_by=user.id,
    )
    session.add(version)
    await session.flush()
    await session.refresh(version)
    return version


async def list_versions(
    session: AsyncSession, user: User, project_id: uuid.UUID, flow_id: uuid.UUID
) -> list[FlowVersion]:
    """Versions of a flow, newest first."""
    flow = await _get_flow(session, user, project_id, flow_id)
    result = await session.scalars(
        select(FlowVersion)
        .where(FlowVersion.flow_id == flow.id)
        .order_by(FlowVersion.version.desc())
    )
    return list(result)


async def get_version(
    session: AsyncSession, user: User, project_id: uuid.UUID, flow_id: uuid.UUID, number: int
) -> FlowVersion:
    """Load version ``number`` of a flow."""
    flow = await _get_flow(session, user, project_id, flow_id)
    version = await session.scalar(
        select(FlowVersion).where(FlowVersion.flow_id == flow.id, FlowVersion.version == number)
    )
    if version is None:
        raise NotFoundError("Flow version not found")
    return version


async def restore_version(
    session: AsyncSession, user: User, project_id: uuid.UUID, flow_id: uuid.UUID, number: int
) -> Flow:
    """Replace the draft with a version's graph (the version itself is unchanged)."""
    version = await get_version(session, user, project_id, flow_id, number)
    flow = await _get_flow(session, user, project_id, flow_id)
    flow.graph = dict(version.graph)
    await session.flush()
    await session.refresh(flow)
    return flow


async def run_flow(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    inputs: dict[str, str],
    version_number: int | None,
    settings: Settings,
) -> Run:
    """Queue a run of the draft or of a specific version."""
    flow = await _get_flow(session, user, project_id, flow_id)
    if version_number is None:
        graph = FlowGraph.model_validate(flow.graph)
    else:
        version = await get_version(session, user, project_id, flow_id, version_number)
        graph = FlowGraph.model_validate(version.graph)
    return await create_run(
        session,
        project_id=flow.project_id,
        graph=graph,
        inputs=inputs,
        source=RunSource.FLOW,
        flow_id=flow.id,
        flow_version=version_number,
        user_id=user.id,
        settings=settings,
    )
