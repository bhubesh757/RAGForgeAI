"""Public chat routes: no auth (``/public/chat/{public_id}``) and API-key chat.

Request order for a public message: load share → limits → run → usage → commit. Unknown,
disabled and paused shares all answer the same 404 ``not_found``.
"""

import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.deps import AppSettings, DbSession
from app.api_keys.auth import InvokeApiKey
from app.core.errors import NotFoundError
from app.db.models import Deployment, DeploymentStatus
from app.db.models.public_chat import ChatChannel
from app.db.session import get_session_factory
from app.deployments.service import DeploymentPausedError
from app.public_chat import conversations
from app.public_chat.schemas import (
    ApiChatRequest,
    ChatFeedback,
    ChatReply,
    ChatRequest,
    PublicConversation,
    PublicShareInfo,
)
from app.public_chat.service import ChatTarget, chat
from app.public_chat.shares import resolve_public_share
from app.usage.limits import enforce_public_chat

router = APIRouter(prefix="/public", tags=["public-chat"])


@router.get("/chat/{public_id}", response_model=PublicShareInfo)
async def get_public_chat(public_id: str, session: DbSession) -> PublicShareInfo:
    """Branding of a shared chat (also used to wake the server)."""
    share, _ = await resolve_public_share(session, public_id)
    return PublicShareInfo(
        title=share.title,
        welcome_message=share.welcome_message,
        starter_questions=list(share.starter_questions or []),
        accent_color=share.accent_color,
    )


@router.post("/chat/{public_id}/messages", response_model=ChatReply)
async def post_public_message(
    public_id: str,
    body: ChatRequest,
    request: Request,
    session: DbSession,
    settings: AppSettings,
) -> ChatReply:
    """Ask the shared assistant (rate limited per IP/share, daily cap in Postgres)."""
    share, deployment = await resolve_public_share(session, public_id)
    await enforce_public_chat(
        request,
        session,
        settings,
        share_id=share.id,
        deployment_id=deployment.id,
        rate_limit_per_min=share.rate_limit_per_min,
        daily_message_cap=share.daily_message_cap,
    )
    return await chat(
        session,
        get_session_factory(),
        settings,
        ChatTarget(deployment=deployment, channel=ChatChannel.SHARE, share=share),
        message=body.message,
        conversation_id=body.conversation_id,
    )


@router.post(
    "/chat/{public_id}/messages/{message_id}/feedback", status_code=status.HTTP_204_NO_CONTENT
)
async def rate_public_message(
    public_id: str, message_id: uuid.UUID, body: ChatFeedback, session: DbSession
) -> Response:
    """👍/👎 on an answer of this shared chat."""
    share, _ = await resolve_public_share(session, public_id)
    await conversations.rate_public_message(session, share, message_id, body.rating)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/chat/{public_id}/conversations/{conversation_id}", response_model=PublicConversation)
async def get_public_conversation(
    public_id: str, conversation_id: uuid.UUID, session: DbSession
) -> PublicConversation:
    """Restore a conversation after a page reload."""
    share, _ = await resolve_public_share(session, public_id)
    return await conversations.public_conversation(session, share, conversation_id)


@router.post("/deployments/{slug}/chat", response_model=ChatReply)
async def api_chat(
    slug: str,
    body: ApiChatRequest,
    session: DbSession,
    api_key: InvokeApiKey,
    settings: AppSettings,
) -> ChatReply:
    """Chat with a deployment using an API key (scope ``invoke``); conversations are per key."""
    deployment = await session.scalar(select(Deployment).where(Deployment.slug == slug))
    if deployment is None or deployment.project_id != api_key.project_id:
        raise NotFoundError("Deployment not found")
    if deployment.status != DeploymentStatus.ACTIVE:
        raise DeploymentPausedError("This deployment is paused")
    user = body.user.strip() if body.user else None
    return await chat(
        session,
        get_session_factory(),
        settings,
        ChatTarget(
            deployment=deployment,
            channel=ChatChannel.API,
            api_key_id=api_key.id,
            external_user=user or None,
        ),
        message=body.message,
        conversation_id=body.conversation_id,
    )
