"""Owner routes for deployment transcripts (``/projects/{pid}/deployments/{did}/conversations``)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import DbSession
from app.auth.dependencies import CurrentUser
from app.public_chat import conversations
from app.public_chat.conversations import MAX_PAGE
from app.public_chat.schemas import ConversationDetail, ConversationList

router = APIRouter(
    prefix="/projects/{project_id}/deployments/{deployment_id}/conversations",
    tags=["deployment-conversations"],
)


@router.get("", response_model=ConversationList)
async def list_conversations(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationList:
    """Transcripts of a deployment, newest activity first."""
    return await conversations.list_conversations(
        session, user, project_id, deployment_id, limit=limit, offset=offset
    )


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    conversation_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> ConversationDetail:
    """One transcript with every message (messages link to their runs)."""
    return await conversations.get_conversation(
        session, user, project_id, deployment_id, conversation_id
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    project_id: uuid.UUID,
    deployment_id: uuid.UUID,
    conversation_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Delete a transcript."""
    await conversations.delete_conversation(
        session, user, project_id, deployment_id, conversation_id
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
