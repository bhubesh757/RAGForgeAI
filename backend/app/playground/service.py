"""Playground sessions and messages; questions run the built-in RAG graph via the runtime."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import KnowledgeBase, PlaygroundMessage, PlaygroundSession, Run, RunSource, User
from app.playground.constants import QUESTION_NODE_ID, MessageRole, MessageStatus
from app.playground.graph import build_playground_graph
from app.playground.schemas import DEFAULT_SESSION_TITLE, MessageCreate, SessionCreate
from app.projects.access import get_accessible_project
from app.runtime.runs import create_run


async def _require_knowledge_base(
    session: AsyncSession, project_id: uuid.UUID, knowledge_base_id: uuid.UUID
) -> None:
    exists = await session.scalar(
        select(KnowledgeBase.id).where(
            KnowledgeBase.id == knowledge_base_id, KnowledgeBase.project_id == project_id
        )
    )
    if exists is None:
        raise NotFoundError("Knowledge base not found")


async def _get_session(
    session: AsyncSession, user: User, project_id: uuid.UUID, session_id: uuid.UUID
) -> PlaygroundSession:
    project = await get_accessible_project(session, project_id, user)
    chat = await session.scalar(
        select(PlaygroundSession).where(
            PlaygroundSession.id == session_id, PlaygroundSession.project_id == project.id
        )
    )
    if chat is None:
        raise NotFoundError("Playground session not found")
    return chat


async def list_sessions(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[PlaygroundSession]:
    """Sessions of a project, newest first."""
    project = await get_accessible_project(session, project_id, user)
    result = await session.scalars(
        select(PlaygroundSession)
        .where(PlaygroundSession.project_id == project.id)
        .order_by(PlaygroundSession.created_at.desc(), PlaygroundSession.id)
    )
    return list(result)


async def create_session(
    session: AsyncSession, user: User, project_id: uuid.UUID, data: SessionCreate
) -> PlaygroundSession:
    """Create a session, optionally bound to a knowledge base of the same project."""
    project = await get_accessible_project(session, project_id, user)
    if data.knowledge_base_id is not None:
        await _require_knowledge_base(session, project.id, data.knowledge_base_id)
    chat = PlaygroundSession(
        project_id=project.id,
        title=(data.title or "").strip() or DEFAULT_SESSION_TITLE,
        knowledge_base_id=data.knowledge_base_id,
    )
    session.add(chat)
    await session.flush()
    await session.refresh(chat)
    return chat


async def delete_session(
    session: AsyncSession, user: User, project_id: uuid.UUID, session_id: uuid.UUID
) -> None:
    """Delete a session and its messages."""
    chat = await _get_session(session, user, project_id, session_id)
    await session.delete(chat)
    await session.flush()


async def list_messages(
    session: AsyncSession, user: User, project_id: uuid.UUID, session_id: uuid.UUID
) -> list[PlaygroundMessage]:
    """Messages oldest first."""
    chat = await _get_session(session, user, project_id, session_id)
    result = await session.scalars(
        select(PlaygroundMessage)
        .where(PlaygroundMessage.session_id == chat.id)
        .order_by(PlaygroundMessage.created_at, PlaygroundMessage.role.desc())
    )
    return list(result)


async def ask_question(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    session_id: uuid.UUID,
    data: MessageCreate,
    settings: Settings,
) -> tuple[PlaygroundMessage, PlaygroundMessage, Run]:
    """Queue a RAG run for the question; returns (user msg, pending assistant msg, run)."""
    chat = await _get_session(session, user, project_id, session_id)
    question = data.question.strip()
    if not question:
        raise ValidationFailedError("The question must not be blank", details={"field": "question"})
    if len(question) > settings.playground_max_question_chars:
        raise ValidationFailedError(
            f"The question exceeds {settings.playground_max_question_chars} characters",
            details={"field": "question"},
        )
    await _require_knowledge_base(session, chat.project_id, data.knowledge_base_id)
    run = await create_run(
        session,
        project_id=chat.project_id,
        graph=build_playground_graph(data.knowledge_base_id, data.config),
        inputs={QUESTION_NODE_ID: question},
        source=RunSource.PLAYGROUND,
        flow_id=None,
        flow_version=None,
        user_id=user.id,
        settings=settings,
    )
    config = {
        "knowledge_base_id": str(data.knowledge_base_id),
        **data.config.model_dump(mode="json", exclude_none=True),
    }
    user_message = PlaygroundMessage(
        session_id=chat.id,
        role=MessageRole.USER,
        content=question,
        status=MessageStatus.COMPLETE,
        run_id=run.id,
        citations=[],
        config=config,
    )
    session.add(user_message)
    await session.flush()
    assistant_message = PlaygroundMessage(
        session_id=chat.id,
        role=MessageRole.ASSISTANT,
        content="",
        status=MessageStatus.PENDING,
        run_id=run.id,
        citations=[],
        config=config,
    )
    session.add(assistant_message)
    await session.flush()
    await session.refresh(user_message)
    await session.refresh(assistant_message)
    return user_message, assistant_message, run


async def set_feedback(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    rating: int,
) -> PlaygroundMessage:
    """Record thumbs up/down on an assistant message."""
    chat = await _get_session(session, user, project_id, session_id)
    message = await session.scalar(
        select(PlaygroundMessage).where(
            PlaygroundMessage.id == message_id, PlaygroundMessage.session_id == chat.id
        )
    )
    if message is None:
        raise NotFoundError("Message not found")
    if message.role != MessageRole.ASSISTANT:
        raise ValidationFailedError("Feedback can only be given on assistant messages")
    message.feedback = rating
    await session.flush()
    await session.refresh(message)
    return message


async def clear_messages(
    session: AsyncSession, user: User, project_id: uuid.UUID, session_id: uuid.UUID
) -> None:
    """Delete every message in a session (runs are kept in history)."""
    chat = await _get_session(session, user, project_id, session_id)
    await session.execute(delete(PlaygroundMessage).where(PlaygroundMessage.session_id == chat.id))
