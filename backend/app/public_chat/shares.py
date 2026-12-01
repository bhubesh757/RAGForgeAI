"""Share settings of a deployment (owner side) and public share resolution.

``public_id`` (``secrets.token_urlsafe(16)``, 128-bit) is the only public handle; rotating it
makes the old link 404 at once. Unknown, disabled and paused all resolve to the same 404.
"""

import secrets
import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.db.base import utcnow
from app.db.models import Deployment, DeploymentShare, DeploymentStatus, User
from app.projects.access import get_accessible_project
from app.public_chat.schemas import ShareOut, ShareUpdate, UsageToday
from app.usage.limits import CHANNEL_SHARE
from app.usage.service import get_today

PUBLIC_ID_BYTES = 16
DEFAULT_ACCENT = "#4f46e5"
TITLE_MAX = 80
PUBLIC_NOT_FOUND = "Not found"
"""One message for unknown, disabled and paused shares (no existence oracle)."""


class ShareNotConfiguredError(AppError):
    """The deployment has no share settings yet (first PUT creates them)."""

    status_code = 404
    code = "share_not_configured"


def new_public_id() -> str:
    """A fresh unguessable public id (22 URL-safe characters)."""
    return secrets.token_urlsafe(PUBLIC_ID_BYTES)


async def _deployment(
    session: AsyncSession, user: User, project_id: uuid.UUID, deployment_id: uuid.UUID
) -> Deployment:
    project = await get_accessible_project(session, project_id, user)
    deployment = await session.scalar(
        select(Deployment).where(
            Deployment.id == deployment_id, Deployment.project_id == project.id
        )
    )
    if deployment is None:
        raise NotFoundError("Deployment not found")
    return deployment


async def _share_of(
    session: AsyncSession, deployment_id: uuid.UUID, *, lock: bool = False
) -> DeploymentShare | None:
    statement = select(DeploymentShare).where(DeploymentShare.deployment_id == deployment_id)
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def share_out(session: AsyncSession, share: DeploymentShare) -> ShareOut:
    """API shape, including today's message count against the cap."""
    used = await get_today(session, deployment_id=share.deployment_id, channel=CHANNEL_SHARE)
    return ShareOut(
        deployment_id=share.deployment_id,
        public_id=share.public_id,
        enabled=share.enabled,
        title=share.title,
        welcome_message=share.welcome_message,
        starter_questions=list(share.starter_questions or []),
        accent_color=share.accent_color,
        rate_limit_per_min=share.rate_limit_per_min,
        daily_message_cap=share.daily_message_cap,
        usage_today=UsageToday(messages=used, cap=share.daily_message_cap),
        rotated_at=share.rotated_at,
        updated_at=share.updated_at,
    )


async def get_share(
    session: AsyncSession, user: User, project_id: uuid.UUID, deployment_id: uuid.UUID
) -> DeploymentShare:
    """The share settings or 404 ``share_not_configured``."""
    deployment = await _deployment(session, user, project_id, deployment_id)
    share = await _share_of(session, deployment.id)
    if share is None:
        raise ShareNotConfiguredError("This deployment is not shared yet")
    return share


async def put_share(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    body: ShareUpdate,
    settings: Settings,
    request: Request | None = None,
) -> DeploymentShare:
    """Create (disabled by default) or update share settings; audits enable/disable."""
    deployment = await _deployment(session, user, project_id, deployment_id)
    share = await _share_of(session, deployment.id, lock=True)
    was_enabled = share.enabled if share is not None else False
    if share is None:
        share = DeploymentShare(
            deployment_id=deployment.id,
            project_id=deployment.project_id,
            public_id=new_public_id(),
            enabled=False,
            title=deployment.name[:TITLE_MAX],
            welcome_message="",
            starter_questions=[],
            accent_color=DEFAULT_ACCENT,
            rate_limit_per_min=settings.public_chat_default_rate_per_min,
            daily_message_cap=settings.public_chat_default_daily_cap,
        )
        session.add(share)
    if body.enabled is not None:
        share.enabled = body.enabled
    if body.title is not None:
        share.title = body.title
    if body.welcome_message is not None:
        share.welcome_message = body.welcome_message.strip()
    if body.starter_questions is not None:
        share.starter_questions = list(body.starter_questions)
    if body.accent_color is not None:
        share.accent_color = body.accent_color.lower()
    if body.rate_limit_per_min is not None:
        share.rate_limit_per_min = min(
            body.rate_limit_per_min, settings.public_chat_max_rate_per_min
        )
    if body.daily_message_cap is not None:
        share.daily_message_cap = min(body.daily_message_cap, settings.public_chat_max_daily_cap)
    share.updated_at = utcnow()
    await session.flush()
    if share.enabled != was_enabled:
        await record_audit(
            session,
            actor_user_id=user.id,
            project_id=deployment.project_id,
            action="share.enabled" if share.enabled else "share.disabled",
            target_type="deployment",
            target_id=deployment.id,
            request=request,
        )
    await session.refresh(share)
    return share


async def rotate_share(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    request: Request | None = None,
) -> DeploymentShare:
    """Issue a new ``public_id``; the old link stops working immediately."""
    deployment = await _deployment(session, user, project_id, deployment_id)
    share = await _share_of(session, deployment.id, lock=True)
    if share is None:
        raise ShareNotConfiguredError("This deployment is not shared yet")
    share.public_id = new_public_id()
    share.rotated_at = utcnow()
    share.updated_at = utcnow()
    await session.flush()
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=deployment.project_id,
        action="share.rotated",
        target_type="deployment",
        target_id=deployment.id,
        request=request,
    )
    await session.refresh(share)
    return share


async def resolve_public_share(
    session: AsyncSession, public_id: str
) -> tuple[DeploymentShare, Deployment]:
    """An enabled share of an active deployment, else the uniform 404."""
    if not public_id or len(public_id) > 64:
        raise NotFoundError(PUBLIC_NOT_FOUND)
    row = (
        await session.execute(
            select(DeploymentShare, Deployment)
            .join(Deployment, Deployment.id == DeploymentShare.deployment_id)
            .where(DeploymentShare.public_id == public_id)
        )
    ).first()
    if row is None:
        raise NotFoundError(PUBLIC_NOT_FOUND)
    share, deployment = row
    if not share.enabled or deployment.status != DeploymentStatus.ACTIVE:
        raise NotFoundError(PUBLIC_NOT_FOUND)
    return share, deployment
