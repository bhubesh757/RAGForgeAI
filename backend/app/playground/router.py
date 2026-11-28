"""Playground HTTP routes."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.playground import service
from app.playground.schemas import (
    AskResponse,
    FeedbackCreate,
    MessageCreate,
    MessageList,
    MessageOut,
    SessionCreate,
    SessionList,
    SessionOut,
)
from app.runs.schemas import RunOut

router = APIRouter(prefix="/projects/{project_id}/playground/sessions", tags=["playground"])


@router.get("", response_model=SessionList)
async def list_sessions(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> SessionList:
    """List playground sessions."""
    chats = await service.list_sessions(session, user, project_id)
    return SessionList(items=[SessionOut.model_validate(chat) for chat in chats])


@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_session(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser, body: SessionCreate | None = None
) -> SessionOut:
    """Create a playground session."""
    chat = await service.create_session(session, user, project_id, body or SessionCreate())
    await session.commit()
    return SessionOut.model_validate(chat)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    project_id: uuid.UUID, session_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a session."""
    await service.delete_session(session, user, project_id, session_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{session_id}/messages", response_model=MessageList)
async def list_messages(
    project_id: uuid.UUID, session_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> MessageList:
    """Messages, oldest first."""
    messages = await service.list_messages(session, user, project_id, session_id)
    return MessageList(items=[MessageOut.model_validate(m) for m in messages])


@router.post(
    "/{session_id}/messages", response_model=AskResponse, status_code=status.HTTP_202_ACCEPTED
)
async def ask(
    project_id: uuid.UUID,
    session_id: uuid.UUID,
    body: MessageCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> AskResponse:
    """Ask a question; follow ``run`` via SSE, then refetch messages."""
    user_message, assistant_message, run = await service.ask_question(
        session, user, project_id, session_id, body, settings
    )
    await session.commit()
    return AskResponse(
        user_message=MessageOut.model_validate(user_message),
        assistant_message=MessageOut.model_validate(assistant_message),
        run=RunOut.model_validate(run),
    )


@router.post("/{session_id}/messages/{message_id}/feedback", response_model=MessageOut)
async def feedback(
    project_id: uuid.UUID,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    body: FeedbackCreate,
    session: DbSession,
    user: CurrentUser,
) -> MessageOut:
    """Rate an assistant message."""
    message = await service.set_feedback(
        session, user, project_id, session_id, message_id, body.rating
    )
    await session.commit()
    return MessageOut.model_validate(message)


@router.delete("/{session_id}/messages", status_code=status.HTTP_204_NO_CONTENT)
async def clear_messages(
    project_id: uuid.UUID, session_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Clear a session's messages."""
    await service.clear_messages(session, user, project_id, session_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
