"""Knowledge base CRUD (tenant-scoped) with document/chunk counts."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import Chunk, Document, KnowledgeBase, User
from app.ingestion.storage import get_storage, knowledge_base_prefix
from app.knowledge_bases.schemas import KnowledgeBaseCreate, KnowledgeBaseOut, KnowledgeBaseUpdate
from app.observability.logging import get_logger
from app.projects.access import get_accessible_project
from app.providers.embeddings.registry import get_embedding_provider
from app.secrets.credentials import project_settings

_logger = get_logger(__name__)


async def get_knowledge_base(
    session: AsyncSession, project_id: uuid.UUID, knowledge_base_id: uuid.UUID
) -> KnowledgeBase:
    """Load a KB inside ``project_id`` (caller already checked project access) or 404."""
    knowledge_base = await session.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id, KnowledgeBase.project_id == project_id
        )
    )
    if knowledge_base is None:
        raise NotFoundError("Knowledge base not found")
    return knowledge_base


async def _counts(
    session: AsyncSession, project_id: uuid.UUID, knowledge_base_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """Return ``{kb_id: (document_count, chunk_count)}`` for the given KBs."""
    if not knowledge_base_ids:
        return {}
    documents = dict(
        (
            await session.execute(
                select(Document.knowledge_base_id, func.count())
                .where(
                    Document.project_id == project_id,
                    Document.knowledge_base_id.in_(knowledge_base_ids),
                )
                .group_by(Document.knowledge_base_id)
            )
        ).all()
    )
    chunks = dict(
        (
            await session.execute(
                select(Chunk.knowledge_base_id, func.count())
                .where(
                    Chunk.project_id == project_id,
                    Chunk.knowledge_base_id.in_(knowledge_base_ids),
                )
                .group_by(Chunk.knowledge_base_id)
            )
        ).all()
    )
    return {kb_id: (documents.get(kb_id, 0), chunks.get(kb_id, 0)) for kb_id in knowledge_base_ids}


async def to_response(session: AsyncSession, knowledge_base: KnowledgeBase) -> KnowledgeBaseOut:
    """Build the API representation of one KB including counts."""
    counts = await _counts(session, knowledge_base.project_id, [knowledge_base.id])
    document_count, chunk_count = counts[knowledge_base.id]
    return KnowledgeBaseOut.from_model(
        knowledge_base, document_count=document_count, chunk_count=chunk_count
    )


async def list_knowledge_bases(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[KnowledgeBaseOut]:
    """List a project's KBs, newest first."""
    await get_accessible_project(session, project_id, user)
    knowledge_bases = list(
        await session.scalars(
            select(KnowledgeBase)
            .where(KnowledgeBase.project_id == project_id)
            .order_by(KnowledgeBase.created_at.desc(), KnowledgeBase.id)
        )
    )
    counts = await _counts(session, project_id, [kb.id for kb in knowledge_bases])
    return [
        KnowledgeBaseOut.from_model(
            kb, document_count=counts[kb.id][0], chunk_count=counts[kb.id][1]
        )
        for kb in knowledge_bases
    ]


async def create_knowledge_base(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    body: KnowledgeBaseCreate,
    settings: Settings,
) -> KnowledgeBase:
    """Create a KB, fixing its embedding provider/model/dimension and chunking params."""
    await get_accessible_project(session, project_id, user)
    chunk_size = body.chunk_size if body.chunk_size is not None else settings.default_chunk_size
    chunk_overlap = (
        body.chunk_overlap if body.chunk_overlap is not None else settings.default_chunk_overlap
    )
    if chunk_overlap >= chunk_size:
        raise ValidationFailedError(
            "chunk_overlap must be smaller than chunk_size",
            details={"chunk_size": chunk_size, "chunk_overlap": chunk_overlap},
        )
    provider_id = body.embedding_provider or settings.default_embedding_provider
    provider = get_embedding_provider(
        provider_id, await project_settings(session, settings, project_id, provider_id)
    )
    knowledge_base = KnowledgeBase(
        project_id=project_id,
        name=body.name.strip(),
        description=body.description,
        embedding_provider=provider.provider_id,
        embedding_model=provider.model,
        embedding_dimension=provider.dimension,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    session.add(knowledge_base)
    await session.flush()
    await session.refresh(knowledge_base)
    return knowledge_base


async def get_accessible_knowledge_base(
    session: AsyncSession, user: User, project_id: uuid.UUID, knowledge_base_id: uuid.UUID
) -> KnowledgeBase:
    """Check project access, then load the KB inside that project."""
    await get_accessible_project(session, project_id, user)
    return await get_knowledge_base(session, project_id, knowledge_base_id)


async def update_knowledge_base(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: KnowledgeBaseUpdate,
) -> KnowledgeBase:
    """Update name/description."""
    knowledge_base = await get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    if body.name is not None:
        knowledge_base.name = body.name.strip()
    if body.description is not None:
        knowledge_base.description = body.description
    await session.flush()
    await session.refresh(knowledge_base)
    return knowledge_base


async def delete_knowledge_base(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Delete the KB (documents and chunks cascade), commit, then remove its files.

    Files are removed after the commit so a failed transaction never loses data; a file
    removal failure only leaves orphaned files behind (logged).
    """
    knowledge_base = await get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    await session.delete(knowledge_base)
    await session.commit()
    try:
        await get_storage(settings).delete_prefix(
            knowledge_base_prefix(project_id, knowledge_base_id)
        )
    except OSError:
        _logger.warning(
            "knowledge_base_files_not_removed", knowledge_base_id=str(knowledge_base_id)
        )
