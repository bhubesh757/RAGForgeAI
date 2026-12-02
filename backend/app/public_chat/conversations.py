"""Reading, deleting and rating stored conversations (owner and public views)."""

import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import Conversation, ConversationMessage, Deployment, DeploymentShare, User
from app.db.models.public_chat import ChatChannel, ChatRole
from app.projects.access import get_accessible_project
from app.public_chat.grounding import Grounding
from app.public_chat.schemas import (
    Citation,
    ConversationDetail,
    ConversationList,
    ConversationSummary,
    Msg,
    PublicConversation,
    PublicMsg,
)
from app.public_chat.shares import PUBLIC_NOT_FOUND

PREVIEW_CHARS = 120
MAX_PAGE = 100


def _citations(raw: list[dict[str, Any]] | None) -> list[Citation]:
    out: list[Citation] = []
    for item in raw or []:
        try:
            out.append(Citation.model_validate(item))
        except ValidationError:
            continue
    return out


def _grounding(raw: dict[str, Any] | None) -> Grounding | None:
    if not raw:
        return None
    try:
        return Grounding.model_validate(raw)
    except ValidationError:
        return None


def msg_out(message: ConversationMessage) -> Msg:
    """Owner view of a message."""
    return Msg(
        id=message.id,
        role=ChatRole(message.role).value,
        content=message.content,
        citations=_citations(message.citations),
        grounding=_grounding(message.grounding),
        feedback=message.feedback,
        run_id=message.run_id,
        created_at=message.created_at,
    )


def public_msg_out(message: ConversationMessage) -> PublicMsg:
    """Public view of a message (no run id, no feedback)."""
    return PublicMsg(
        id=message.id,
        role=ChatRole(message.role).value,
        content=message.content,
        citations=_citations(message.citations),
        grounding=_grounding(message.grounding),
        created_at=message.created_at,
    )


def _summary(conversation: Conversation, preview: str | None) -> ConversationSummary:
    return ConversationSummary(
        id=conversation.id,
        channel=ChatChannel(conversation.channel).value,
        external_user=conversation.external_user,
        message_count=conversation.message_count,
        preview=(preview or "")[:PREVIEW_CHARS],
        created_at=conversation.created_at,
        last_message_at=conversation.last_message_at,
    )


async def _owner_deployment(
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


async def _messages(session: AsyncSession, conversation_id: uuid.UUID) -> list[ConversationMessage]:
    rows = await session.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at, ConversationMessage.id)
    )
    return _user_first(list(rows))


def _user_first(messages: list[ConversationMessage]) -> list[ConversationMessage]:
    """Stable order: by time, and a user turn before the reply stored in the same instant."""
    return sorted(
        messages, key=lambda m: (m.created_at, 0 if str(m.role) == ChatRole.USER.value else 1)
    )


async def list_conversations(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> ConversationList:
    """Conversations of a deployment, newest activity first, with a first-message preview."""
    if not 1 <= limit <= MAX_PAGE or offset < 0:
        raise ValidationFailedError(f"limit must be 1..{MAX_PAGE} and offset >= 0")
    deployment = await _owner_deployment(session, user, project_id, deployment_id)
    total = int(
        await session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.deployment_id == deployment.id)
        )
        or 0
    )
    conversations = list(
        await session.scalars(
            select(Conversation)
            .where(Conversation.deployment_id == deployment.id)
            .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    previews: dict[uuid.UUID, str] = {}
    if conversations:
        ranked = (
            select(
                ConversationMessage.conversation_id,
                ConversationMessage.content,
                func.row_number()
                .over(
                    partition_by=ConversationMessage.conversation_id,
                    order_by=(ConversationMessage.created_at, ConversationMessage.id),
                )
                .label("rank"),
            )
            .where(
                ConversationMessage.conversation_id.in_([c.id for c in conversations]),
                ConversationMessage.role == ChatRole.USER.value,
            )
            .subquery()
        )
        rows = await session.execute(
            select(ranked.c.conversation_id, ranked.c.content).where(ranked.c.rank == 1)
        )
        previews = {conversation_id: content for conversation_id, content in rows.all()}
    return ConversationList(
        items=[_summary(c, previews.get(c.id)) for c in conversations], total=total
    )


async def _owner_conversation(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> Conversation:
    deployment = await _owner_deployment(session, user, project_id, deployment_id)
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.deployment_id == deployment.id
        )
    )
    if conversation is None:
        raise NotFoundError("Conversation not found")
    return conversation


async def get_conversation(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> ConversationDetail:
    """A conversation with every message (owner view, links to runs)."""
    conversation = await _owner_conversation(
        session, user, project_id, deployment_id, conversation_id
    )
    messages = await _messages(session, conversation.id)
    preview = next((m.content for m in messages if str(m.role) == ChatRole.USER.value), None)
    return ConversationDetail(
        conversation=_summary(conversation, preview), messages=[msg_out(m) for m in messages]
    )


async def delete_conversation(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> None:
    """Delete a transcript (its runs stay in Runs)."""
    conversation = await _owner_conversation(
        session, user, project_id, deployment_id, conversation_id
    )
    await session.delete(conversation)
    await session.flush()


async def public_conversation(
    session: AsyncSession, share: DeploymentShare, conversation_id: uuid.UUID
) -> PublicConversation:
    """Messages of a conversation that belongs to this share (else the uniform 404)."""
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.share_id == share.id
        )
    )
    if conversation is None:
        raise NotFoundError(PUBLIC_NOT_FOUND)
    messages = await _messages(session, conversation.id)
    return PublicConversation(
        conversation_id=conversation.id, messages=[public_msg_out(m) for m in messages]
    )


async def rate_public_message(
    session: AsyncSession, share: DeploymentShare, message_id: uuid.UUID, rating: int
) -> None:
    """Thumbs up/down on an assistant message of this share's conversations."""
    message = await session.scalar(
        select(ConversationMessage)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(ConversationMessage.id == message_id, Conversation.share_id == share.id)
    )
    if message is None or str(message.role) != ChatRole.ASSISTANT.value:
        raise NotFoundError(PUBLIC_NOT_FOUND)
    message.feedback = rating
    await session.flush()
