"""Document operations: upload (store + queue ingestion), list, get, delete, reindex, chunks."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError
from app.db.models import Chunk, Document, DocumentStatus, User
from app.ingestion.pipeline import DOCUMENT_ID_KEY
from app.ingestion.storage import build_document_key, get_storage
from app.ingestion.validation import validate_upload
from app.jobs.contract import JobKind
from app.jobs.queue import enqueue_job
from app.knowledge_bases.service import get_accessible_knowledge_base
from app.observability.logging import get_logger

REINDEXABLE_STATUSES = frozenset({DocumentStatus.INDEXED, DocumentStatus.FAILED})

_logger = get_logger(__name__)


async def _get_document(
    session: AsyncSession,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Document:
    """Load a document inside the given project/KB or 404."""
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.knowledge_base_id == knowledge_base_id,
            Document.project_id == project_id,
        )
    )
    if document is None:
        raise NotFoundError("Document not found")
    return document


async def upload_document(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    filename: str | None,
    data: bytes,
    settings: Settings,
) -> Document:
    """Validate and store an upload, then create a queued document + ingestion job."""
    await get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    upload = validate_upload(filename, data, settings)
    storage = get_storage(settings)
    storage_key = build_document_key(project_id, knowledge_base_id, upload.extension)
    await storage.save(storage_key, data)
    try:
        document = Document(
            knowledge_base_id=knowledge_base_id,
            project_id=project_id,
            filename=upload.filename,
            content_type=upload.content_type,
            size_bytes=upload.size_bytes,
            sha256=upload.sha256,
            storage_key=storage_key,
            status=DocumentStatus.QUEUED,
            doc_metadata={},
            chunk_count=0,
        )
        session.add(document)
        await session.flush()
        await enqueue_job(
            session, JobKind.INGEST_DOCUMENT, {DOCUMENT_ID_KEY: str(document.id)}, project_id
        )
        await session.refresh(document)
    except Exception:
        await storage.delete(storage_key)
        raise
    return document


async def list_documents(
    session: AsyncSession, user: User, project_id: uuid.UUID, knowledge_base_id: uuid.UUID
) -> list[Document]:
    """List documents of a KB, newest first."""
    await get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    return list(
        await session.scalars(
            select(Document)
            .where(
                Document.project_id == project_id,
                Document.knowledge_base_id == knowledge_base_id,
            )
            .order_by(Document.created_at.desc(), Document.id)
        )
    )


async def get_document(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Document:
    """Get one document."""
    await get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    return await _get_document(session, project_id, knowledge_base_id, document_id)


async def delete_document(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Delete the document row (chunks + vectors cascade), commit, then remove its file."""
    document = await get_document(session, user, project_id, knowledge_base_id, document_id)
    storage_key = document.storage_key
    await session.delete(document)
    await session.commit()
    try:
        await get_storage(settings).delete(storage_key)
    except OSError:
        _logger.warning("document_file_not_removed", document_id=str(document_id))


async def reindex_document(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Document:
    """Re-queue ingestion for an ``indexed`` or ``failed`` document (409 otherwise)."""
    document = await get_document(session, user, project_id, knowledge_base_id, document_id)
    if document.status not in REINDEXABLE_STATUSES:
        raise ConflictError(
            f"Document cannot be reindexed while {document.status}",
            details={"status": str(document.status)},
        )
    document.status = DocumentStatus.QUEUED
    document.error_message = None
    await session.flush()
    await enqueue_job(
        session, JobKind.INGEST_DOCUMENT, {DOCUMENT_ID_KEY: str(document.id)}, project_id
    )
    await session.refresh(document)
    return document


async def list_chunks(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
) -> list[Chunk]:
    """List a document's chunks ordered by ``chunk_index`` (vectors not loaded)."""
    document = await get_document(session, user, project_id, knowledge_base_id, document_id)
    return list(
        await session.scalars(
            select(Chunk)
            .options(defer(Chunk.embedding))
            .where(Chunk.document_id == document.id, Chunk.project_id == project_id)
            .order_by(Chunk.chunk_index)
        )
    )
