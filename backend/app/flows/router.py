"""Flow, version, validation and run-submission HTTP routes."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.flows import service
from app.flows.schemas import (
    FlowCreate,
    FlowOut,
    FlowRunRequest,
    FlowSummaryList,
    FlowUpdate,
    FlowVersionList,
    FlowVersionOut,
    ValidateRequest,
    ValidationResult,
    VersionCreate,
)
from app.runs.schemas import RunOut

router = APIRouter(prefix="/projects/{project_id}/flows", tags=["flows"])


@router.get("", response_model=FlowSummaryList)
async def list_flows(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> FlowSummaryList:
    """List flows in a project."""
    return FlowSummaryList(items=await service.list_flows(session, user, project_id))


@router.post("", response_model=FlowOut, status_code=status.HTTP_201_CREATED)
async def create_flow(
    project_id: uuid.UUID,
    body: FlowCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> FlowOut:
    """Create a flow."""
    flow = await service.create_flow(session, user, project_id, body, settings)
    await session.commit()
    return FlowOut.model_validate(flow)


@router.get("/{flow_id}", response_model=FlowOut)
async def get_flow(
    project_id: uuid.UUID, flow_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> FlowOut:
    """Get a flow with its draft graph."""
    return FlowOut.model_validate(await service.get_flow(session, user, project_id, flow_id))


@router.put("/{flow_id}", response_model=FlowOut)
async def update_flow(
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    body: FlowUpdate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> FlowOut:
    """Save the draft (name/description/graph)."""
    flow = await service.update_flow(session, user, project_id, flow_id, body, settings)
    await session.commit()
    return FlowOut.model_validate(flow)


@router.delete("/{flow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_flow(
    project_id: uuid.UUID, flow_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a flow."""
    await service.delete_flow(session, user, project_id, flow_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{flow_id}/validate", response_model=ValidationResult)
async def validate_flow(
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    body: ValidateRequest | None = None,
) -> ValidationResult:
    """Validate the body graph or the saved draft."""
    graph = body.graph if body else None
    return await service.validate_flow(session, user, project_id, flow_id, graph, settings)


@router.post(
    "/{flow_id}/versions", response_model=FlowVersionOut, status_code=status.HTTP_201_CREATED
)
async def create_version(
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    body: VersionCreate | None = None,
) -> FlowVersionOut:
    """Snapshot the current draft as a new immutable version."""
    note = body.note if body else ""
    version = await service.create_version(session, user, project_id, flow_id, note, settings)
    await session.commit()
    return FlowVersionOut.model_validate(version)


@router.get("/{flow_id}/versions", response_model=FlowVersionList)
async def list_versions(
    project_id: uuid.UUID, flow_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> FlowVersionList:
    """List versions, newest first."""
    versions = await service.list_versions(session, user, project_id, flow_id)
    return FlowVersionList(items=[FlowVersionOut.model_validate(v) for v in versions])


@router.get("/{flow_id}/versions/{number}", response_model=FlowVersionOut)
async def get_version(
    project_id: uuid.UUID, flow_id: uuid.UUID, number: int, session: DbSession, user: CurrentUser
) -> FlowVersionOut:
    """Get one version."""
    version = await service.get_version(session, user, project_id, flow_id, number)
    return FlowVersionOut.model_validate(version)


@router.post("/{flow_id}/versions/{number}/restore", response_model=FlowOut)
async def restore_version(
    project_id: uuid.UUID, flow_id: uuid.UUID, number: int, session: DbSession, user: CurrentUser
) -> FlowOut:
    """Restore a version into the draft."""
    flow = await service.restore_version(session, user, project_id, flow_id, number)
    await session.commit()
    return FlowOut.model_validate(flow)


@router.post("/{flow_id}/runs", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
async def run_flow(
    project_id: uuid.UUID,
    flow_id: uuid.UUID,
    body: FlowRunRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> RunOut:
    """Validate and queue a run of the draft or a given version."""
    run = await service.run_flow(
        session, user, project_id, flow_id, body.inputs, body.version, settings
    )
    await session.commit()
    return RunOut.model_validate(run)
