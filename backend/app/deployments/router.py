"""Deployment management routes (user auth) and the public invoke route (API-key auth)."""

import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import AppSettings, DbSession
from app.api_keys.auth import InvokeApiKey
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.db.session import get_session_factory
from app.deployments import service
from app.deployments.schemas import (
    DeploymentCreate,
    DeploymentList,
    DeploymentOut,
    DeploymentUpdate,
    InvokeRequest,
    InvokeResponse,
)
from app.deployments.urls import public_base_url

router = APIRouter(prefix="/projects/{project_id}/deployments", tags=["deployments"])
public_router = APIRouter(prefix="/public/deployments", tags=["deployments"])


@router.get("", response_model=DeploymentList)
async def list_deployments(
    project_id: uuid.UUID,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> DeploymentList:
    """List deployments in a project."""
    base = public_base_url(request, settings)
    rows = await service.list_deployments(session, user, project_id)
    return DeploymentList(items=[service.to_out(row, base, settings) for row in rows])


@router.post("", response_model=DeploymentOut, status_code=status.HTTP_201_CREATED)
async def create_deployment(
    project_id: uuid.UUID,
    body: DeploymentCreate,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> DeploymentOut:
    """Publish a flow version."""
    row = await service.create_deployment(session, user, project_id, body)
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=row.deployment.project_id,
        action="deployment.created",
        target_type="deployment",
        target_id=row.deployment.id,
        request=request,
    )
    await session.commit()
    return service.to_out(row, public_base_url(request, settings), settings)


@router.patch("/{deployment_id}", response_model=DeploymentOut)
async def update_deployment(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    body: DeploymentUpdate,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> DeploymentOut:
    """Pause/resume, rename or re-pin a deployment."""
    row = await service.update_deployment(session, user, project_id, deployment_id, body)
    await session.commit()
    return service.to_out(row, public_base_url(request, settings), settings)


@router.delete("/{deployment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deployment(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    request: Request,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Delete a deployment."""
    await service.delete_deployment(session, user, project_id, deployment_id)
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=project_id,
        action="deployment.deleted",
        target_type="deployment",
        target_id=deployment_id,
        request=request,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@public_router.post("/{slug}/invoke", response_model=InvokeResponse)
async def invoke_deployment(
    slug: str,
    body: InvokeRequest,
    session: DbSession,
    api_key: InvokeApiKey,
    settings: AppSettings,
) -> InvokeResponse:
    """Run the deployment synchronously (``Authorization: Bearer rfk_...``, scope ``invoke``)."""
    return await service.invoke_deployment(
        session,
        get_session_factory(),
        api_key.project_id,
        slug,
        body.inputs,
        settings,
        api_key_id=api_key.id,
    )
