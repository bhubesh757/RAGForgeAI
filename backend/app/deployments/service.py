"""Deployment CRUD (project-scoped) and synchronous invocation."""

import re
import secrets
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationFailedError
from app.db.base import utcnow
from app.db.models import (
    Deployment,
    DeploymentStatus,
    Flow,
    FlowVersion,
    RunSource,
    User,
)
from app.deployments.execution import (
    INVOKE_TIMEOUT_CODE,
    create_sync_run,
    execute_sync_run,
    normalize_inputs,
)
from app.deployments.schemas import (
    DeploymentCreate,
    DeploymentOut,
    DeploymentUpdate,
    InvokeError,
    InvokeResponse,
)
from app.deployments.urls import invoke_url
from app.flows.schema import FlowGraph
from app.projects.access import get_accessible_project
from app.usage.service import record_usage

_SLUG_MIN = 3
_SLUG_MAX = 48
_SLUG_SUFFIX_BYTES = 3
_NON_SLUG = re.compile(r"[^a-z0-9]+")
API_CHANNEL = "api"


class DeploymentPausedError(AppError):
    """The deployment is paused and does not accept invocations."""

    status_code = 409
    code = "deployment_paused"


@dataclass(frozen=True)
class DeploymentRow:
    """A deployment with its pinned version number."""

    deployment: Deployment
    version_number: int


def to_out(row: DeploymentRow, base_url: str, settings: Settings) -> DeploymentOut:
    """API representation of a deployment."""
    deployment = row.deployment
    return DeploymentOut(
        id=deployment.id,
        name=deployment.name,
        slug=deployment.slug,
        flow_id=deployment.flow_id,
        flow_version_id=deployment.flow_version_id,
        flow_version_number=row.version_number,
        status=DeploymentStatus(deployment.status),
        invoke_url=invoke_url(base_url, settings, deployment.slug),
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        last_invoked_at=deployment.last_invoked_at,
        invocation_count=deployment.invocation_count,
    )


def slugify(name: str) -> str:
    """A slug candidate from a display name (``^[a-z0-9-]{3,48}$``)."""
    slug = _NON_SLUG.sub("-", name.lower()).strip("-")[:_SLUG_MAX].strip("-")
    if len(slug) < _SLUG_MIN:
        slug = (slug + "-deployment").strip("-")[:_SLUG_MAX]
    return slug


async def _slug_taken(session: AsyncSession, slug: str) -> bool:
    return (await session.scalar(select(Deployment.id).where(Deployment.slug == slug))) is not None


async def _unique_slug(session: AsyncSession, name: str) -> str:
    base = slugify(name)
    candidate = base
    while await _slug_taken(session, candidate):
        suffix = secrets.token_hex(_SLUG_SUFFIX_BYTES)
        candidate = f"{base[: _SLUG_MAX - len(suffix) - 1]}-{suffix}"
    return candidate


async def _get_flow(session: AsyncSession, project_id: uuid.UUID, flow_id: uuid.UUID) -> Flow:
    flow = await session.scalar(
        select(Flow).where(Flow.id == flow_id, Flow.project_id == project_id)
    )
    if flow is None:
        raise NotFoundError("Flow not found")
    return flow


async def _resolve_version(
    session: AsyncSession, flow: Flow, flow_version_id: uuid.UUID | None
) -> FlowVersion:
    statement = select(FlowVersion).where(FlowVersion.flow_id == flow.id)
    if flow_version_id is not None:
        statement = statement.where(FlowVersion.id == flow_version_id)
    else:
        statement = statement.order_by(FlowVersion.version.desc()).limit(1)
    version = await session.scalar(statement)
    if version is None:
        if flow_version_id is not None:
            raise NotFoundError("Flow version not found for this flow")
        raise ValidationFailedError(
            "The flow has no saved versions; save a version before deploying",
            details={"field": "flow_id", "code": "flow_has_no_versions"},
        )
    return version


async def _rows(session: AsyncSession, project_id: uuid.UUID) -> list[DeploymentRow]:
    result = await session.execute(
        select(Deployment, FlowVersion.version)
        .join(FlowVersion, FlowVersion.id == Deployment.flow_version_id)
        .where(Deployment.project_id == project_id)
        .order_by(Deployment.created_at.desc(), Deployment.id)
    )
    return [DeploymentRow(deployment, version) for deployment, version in result.all()]


async def _get(
    session: AsyncSession, project_id: uuid.UUID, deployment_id: uuid.UUID
) -> Deployment:
    deployment = await session.scalar(
        select(Deployment).where(
            Deployment.id == deployment_id, Deployment.project_id == project_id
        )
    )
    if deployment is None:
        raise NotFoundError("Deployment not found")
    return deployment


async def _row(session: AsyncSession, deployment: Deployment) -> DeploymentRow:
    await session.refresh(deployment)
    version = await session.scalar(
        select(FlowVersion.version).where(FlowVersion.id == deployment.flow_version_id)
    )
    return DeploymentRow(deployment, int(version or 0))


async def list_project_deployments(
    session: AsyncSession, project_id: uuid.UUID
) -> list[DeploymentRow]:
    """Deployments of a project (no access check; used by the MCP server)."""
    return await _rows(session, project_id)


async def list_deployments(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[DeploymentRow]:
    """Deployments of an accessible project, newest first."""
    project = await get_accessible_project(session, project_id, user)
    return await _rows(session, project.id)


async def create_deployment(
    session: AsyncSession, user: User, project_id: uuid.UUID, data: DeploymentCreate
) -> DeploymentRow:
    """Create an active deployment pinned to a version of a flow in the project."""
    project = await get_accessible_project(session, project_id, user)
    flow = await _get_flow(session, project.id, data.flow_id)
    version = await _resolve_version(session, flow, data.flow_version_id)
    if data.slug is not None:
        if await _slug_taken(session, data.slug):
            raise ConflictError("A deployment with this slug already exists")
        slug = data.slug
    else:
        slug = await _unique_slug(session, data.name)
    deployment = Deployment(
        project_id=project.id,
        flow_id=flow.id,
        flow_version_id=version.id,
        name=data.name.strip(),
        slug=slug,
        status=DeploymentStatus.ACTIVE,
        invocation_count=0,
        created_by=user.id,
    )
    session.add(deployment)
    await session.flush()
    return await _row(session, deployment)


async def update_deployment(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    data: DeploymentUpdate,
) -> DeploymentRow:
    """Pause/resume, rename or re-pin (to a version of the same flow)."""
    project = await get_accessible_project(session, project_id, user)
    deployment = await _get(session, project.id, deployment_id)
    if data.status is not None:
        deployment.status = data.status
    if data.name is not None:
        deployment.name = data.name.strip()
    if data.flow_version_id is not None:
        flow = await _get_flow(session, project.id, deployment.flow_id)
        version = await _resolve_version(session, flow, data.flow_version_id)
        deployment.flow_version_id = version.id
    await session.flush()
    return await _row(session, deployment)


async def delete_deployment(
    session: AsyncSession, user: User, project_id: uuid.UUID, deployment_id: uuid.UUID
) -> None:
    """Delete a deployment (its past runs stay in history)."""
    project = await get_accessible_project(session, project_id, user)
    deployment = await _get(session, project.id, deployment_id)
    await session.delete(deployment)
    await session.flush()


def input_names(graph: dict[str, Any]) -> list[dict[str, str]]:
    """Input nodes of a graph snapshot as ``[{id, name}]`` (for discovery/MCP)."""
    return [
        {"id": str(node.get("id")), "name": str((node.get("config") or {}).get("name", "input"))}
        for node in graph.get("nodes", [])
        if node.get("type") == "core.input"
    ]


async def invoke_deployment(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    project_id: uuid.UUID,
    slug: str,
    raw_inputs: dict[str, Any],
    settings: Settings,
    *,
    api_key_id: uuid.UUID | None = None,
) -> InvokeResponse:
    """Run the deployment's pinned version synchronously for an API key of ``project_id``.

    A key from another project gets 404 (existence is not revealed). The run is tagged
    channel ``api`` and counted in ``usage_daily`` (v0.5).
    """
    deployment = await session.scalar(
        select(Deployment).where(Deployment.slug == slug).with_for_update()
    )
    if deployment is None or deployment.project_id != project_id:
        raise NotFoundError("Deployment not found")
    if deployment.status != DeploymentStatus.ACTIVE:
        raise DeploymentPausedError("This deployment is paused")
    version = await session.scalar(
        select(FlowVersion).where(FlowVersion.id == deployment.flow_version_id)
    )
    if version is None:
        raise NotFoundError("Deployment flow version not found")
    graph = FlowGraph.model_validate(version.graph)
    run = await create_sync_run(
        session,
        project_id=deployment.project_id,
        graph=graph,
        inputs=normalize_inputs(graph, raw_inputs, settings),
        source=RunSource.DEPLOYMENT,
        flow_id=deployment.flow_id,
        flow_version=version.version,
        settings=settings,
    )
    run.deployment_id = deployment.id
    run.channel = API_CHANNEL
    deployment.invocation_count += 1
    deployment.last_invoked_at = utcnow()
    await session.commit()
    result = await execute_sync_run(
        run.id, session_factory, settings, settings.deployment_invoke_timeout_seconds
    )
    finished = result.run
    error: InvokeError | None = None
    if result.timed_out:
        error = InvokeError(
            code=INVOKE_TIMEOUT_CODE,
            message=(
                f"The invocation exceeded {settings.deployment_invoke_timeout_seconds:g} seconds"
            ),
        )
    elif finished.error:
        error = InvokeError(
            code=str(finished.error.get("code", "run_failed")),
            message=str(finished.error.get("message", "The run failed")),
        )
    tokens = (finished.metrics or {}).get("total_tokens")
    await record_usage(
        session,
        project_id=deployment.project_id,
        deployment_id=deployment.id,
        api_key_id=api_key_id,
        channel=API_CHANNEL,
        ok=error is None,
        tokens=int(tokens) if isinstance(tokens, int | float) else None,
    )
    await session.commit()
    return InvokeResponse(
        run_id=finished.id, status=str(finished.status), outputs=finished.outputs, error=error
    )


async def version_graph(session: AsyncSession, flow_version_id: uuid.UUID) -> dict[str, Any]:
    """The graph JSON of a flow version (empty graph when missing)."""
    graph = await session.scalar(select(FlowVersion.graph).where(FlowVersion.id == flow_version_id))
    return dict(graph or {})
