"""Owner share settings of a deployment: ``/projects/{pid}/deployments/{did}/share``."""

import uuid

from fastapi import APIRouter, Request

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.public_chat import shares
from app.public_chat.schemas import ShareOut, ShareUpdate

router = APIRouter(
    prefix="/projects/{project_id}/deployments/{deployment_id}/share", tags=["deployment-share"]
)


@router.get("", response_model=ShareOut)
async def get_share(
    project_id: uuid.UUID, deployment_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> ShareOut:
    """Share settings (404 ``share_not_configured`` before the first PUT)."""
    share = await shares.get_share(session, user, project_id, deployment_id)
    return await shares.share_out(session, share)


@router.put("", response_model=ShareOut)
async def put_share(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    body: ShareUpdate,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> ShareOut:
    """Create or update the share (``enabled`` is the kill switch)."""
    share = await shares.put_share(
        session, user, project_id, deployment_id, body, settings, request
    )
    out = await shares.share_out(session, share)
    await session.commit()
    return out


@router.post("/rotate", response_model=ShareOut)
async def rotate_share(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    request: Request,
    session: DbSession,
    user: CurrentUser,
) -> ShareOut:
    """New public id; the old link returns 404 immediately."""
    share = await shares.rotate_share(session, user, project_id, deployment_id, request)
    out = await shares.share_out(session, share)
    await session.commit()
    return out
