"""Website source routes (Contract S): ``/projects/{pid}/knowledge-bases/{kb}/sources``."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.knowledge_bases import sources_service as service
from app.knowledge_bases.sources_schemas import KbSourceCreate, KbSourceList, KbSourceOut

router = APIRouter(
    prefix="/projects/{project_id}/knowledge-bases/{knowledge_base_id}/sources",
    tags=["knowledge-base-sources"],
)


@router.get("", response_model=KbSourceList)
async def list_sources(
    project_id: uuid.UUID, knowledge_base_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> KbSourceList:
    """Website sources of a knowledge base."""
    sources = await service.list_sources(session, user, project_id, knowledge_base_id)
    return KbSourceList(items=[KbSourceOut.model_validate(source) for source in sources])


@router.post("", response_model=KbSourceOut, status_code=status.HTTP_202_ACCEPTED)
async def create_source(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: KbSourceCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> KbSourceOut:
    """Add a website and queue its first sync."""
    source = await service.create_source(
        session, user, project_id, knowledge_base_id, body, settings
    )
    out = KbSourceOut.model_validate(source)
    await session.commit()
    return out


@router.post("/{source_id}/sync", response_model=KbSourceOut, status_code=status.HTTP_202_ACCEPTED)
async def sync_source(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    source_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> KbSourceOut:
    """Queue a re-sync (skips unchanged pages, replaces changed ones, removes vanished ones)."""
    source = await service.sync_source(session, user, project_id, knowledge_base_id, source_id)
    out = KbSourceOut.model_validate(source)
    await session.commit()
    return out


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    source_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> Response:
    """Delete the source with its documents and chunks."""
    await service.delete_source(session, user, project_id, knowledge_base_id, source_id, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
