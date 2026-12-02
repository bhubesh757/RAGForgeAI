"""Ingestion job handler: storage → parse → normalize → chunk → embed → index.

Status transitions: ``queued → processing → indexed | failed``. Chunks are replaced in a
single transaction only after every step succeeded, so a failed reindex leaves the
previous chunks intact. Failures store a client-safe ``error_message``:

* parse/validation/configuration failures are permanent (:class:`PermanentJobError`);
* provider failures are re-raised so the worker retries with backoff;
* unexpected errors store a generic message and are re-raised (details only in logs).
"""

import asyncio
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderNotConfiguredError, ProviderRateLimitedError
from app.db.base import utcnow
from app.db.models import Document, DocumentStatus, KnowledgeBase
from app.ingestion.chunking import chunk_text
from app.ingestion.formats import EXTENSION_FORMATS
from app.ingestion.metadata import chunk_metadata, document_metadata
from app.ingestion.normalize import assemble_text
from app.ingestion.parsers.base import DocumentParseError
from app.ingestion.parsing import parse_document
from app.ingestion.storage import StorageKeyError, StorageObjectNotFoundError, get_storage
from app.jobs.contract import PermanentJobError
from app.observability.logging import get_logger
from app.providers.embeddings.base import EmbeddingProvider
from app.rag.vector_store.base import ChunkRecord
from app.rag.vector_store.pgvector_store import PgVectorStore
from app.secrets.credentials import kb_embedding_provider_detached

DOCUMENT_ID_KEY = "document_id"
EMPTY_DOCUMENT_MESSAGE = (
    "No extractable text was found in the document. Scanned or image-only files are not "
    "supported (no OCR)."
)
MISSING_FILE_MESSAGE = "The stored source file is missing; upload the document again."
UNSUPPORTED_FORMAT_MESSAGE = "The document format is not supported."
INTERNAL_FAILURE_MESSAGE = "Ingestion failed due to an internal error; try reindexing."
MAX_ERROR_MESSAGE_CHARS = 1000

_logger = get_logger(__name__)


class _PermanentIngestionError(Exception):
    """A failure that retrying cannot fix; ``message`` is client-safe."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class _Target:
    """Everything needed to process one document outside a DB session."""

    document: Document
    knowledge_base: KnowledgeBase


@dataclass(frozen=True)
class _IndexResult:
    """Chunks and document metadata produced by a successful run."""

    chunks: list[ChunkRecord]
    metadata: dict[str, Any]


def _parse_document_id(payload: dict[str, Any]) -> uuid.UUID:
    """Read the document id from the job payload."""
    try:
        return uuid.UUID(str(payload[DOCUMENT_ID_KEY]))
    except (KeyError, ValueError):
        raise PermanentJobError("Invalid ingest_document payload") from None


async def _start_processing(
    session_factory: async_sessionmaker[AsyncSession], document_id: uuid.UUID
) -> _Target | None:
    """Mark the document ``processing``; ``None`` if it no longer exists."""
    async with session_factory() as session:
        document = await session.get(Document, document_id, with_for_update=True)
        if document is None or document.status == DocumentStatus.DELETED:
            return None
        knowledge_base = await session.get(KnowledgeBase, document.knowledge_base_id)
        if knowledge_base is None:
            return None
        document.status = DocumentStatus.PROCESSING
        document.error_message = None
        await session.commit()
        return _Target(document=document, knowledge_base=knowledge_base)


async def _embed(
    provider: EmbeddingProvider, texts: list[str], settings: Settings
) -> list[list[float]]:
    """Embed ``texts`` in batches, waiting out per-minute provider rate limits between batches.

    Free-tier embedding quotas are per minute, so a large document can exceed them part-way;
    each rate-limited batch is retried after ``embedding_rate_limit_wait_seconds`` (up to
    ``embedding_rate_limit_retries`` times) instead of failing the whole document.
    """
    vectors: list[list[float]] = []
    batch_size = settings.embedding_batch_size
    for offset in range(0, len(texts), batch_size):
        batch = texts[offset : offset + batch_size]
        for attempt in range(settings.embedding_rate_limit_retries + 1):
            try:
                vectors.extend(await provider.embed(batch))
                break
            except ProviderRateLimitedError:
                if attempt >= settings.embedding_rate_limit_retries:
                    raise
                _logger.info("embedding_rate_limited_waiting", offset=offset, attempt=attempt + 1)
                await asyncio.sleep(settings.embedding_rate_limit_wait_seconds)
    return vectors


def _format_suffix(document: Document) -> str:
    """The extension that decides the parser.

    Uploads use their filename; imported web pages are named after the page title, so their
    format comes from the server-generated storage key (``.md`` text or ``.pdf``).
    """
    name = document.storage_key if document.source_id is not None else document.filename
    return PurePosixPath(name).suffix.lower()


async def _build_index(
    target: _Target, settings: Settings, session_factory: async_sessionmaker[AsyncSession]
) -> _IndexResult:
    """Run every processing step for ``target`` without touching the database."""
    document, knowledge_base = target.document, target.knowledge_base
    document_format = EXTENSION_FORMATS.get(_format_suffix(document))
    if document_format is None:
        raise _PermanentIngestionError(UNSUPPORTED_FORMAT_MESSAGE)
    try:
        provider = await kb_embedding_provider_detached(session_factory, knowledge_base, settings)
    except ProviderNotConfiguredError as exc:
        raise _PermanentIngestionError(exc.message) from None
    try:
        data = await get_storage(settings).read(document.storage_key)
    except (StorageObjectNotFoundError, StorageKeyError):
        raise _PermanentIngestionError(MISSING_FILE_MESSAGE) from None
    try:
        parsed = await parse_document(document_format, data, settings)
    except DocumentParseError as exc:
        raise _PermanentIngestionError(exc.message) from None
    assembled = assemble_text(parsed)
    chunks = chunk_text(assembled.text, knowledge_base.chunk_size, knowledge_base.chunk_overlap)
    if not chunks:
        raise _PermanentIngestionError(EMPTY_DOCUMENT_MESSAGE)
    vectors = await _embed(provider, [chunk.content for chunk in chunks], settings)
    records = [
        ChunkRecord(
            chunk_index=chunk.index,
            content=chunk.content,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            embedding=vector,
            metadata=chunk_metadata(chunk, assembled),
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    metadata = document_metadata(document.filename, document_format, parsed, assembled.text)
    return _IndexResult(chunks=records, metadata=metadata)


async def _complete(
    session_factory: async_sessionmaker[AsyncSession], target: _Target, result: _IndexResult
) -> None:
    """Atomically replace chunks and mark the document ``indexed``."""
    async with session_factory() as session:
        document = await session.get(Document, target.document.id, with_for_update=True)
        if document is None:
            _logger.info(
                "ingest_document_deleted_during_processing", document_id=str(target.document.id)
            )
            return
        await PgVectorStore(session).replace_document_chunks(
            project_id=document.project_id,
            knowledge_base_id=document.knowledge_base_id,
            document_id=document.id,
            chunks=result.chunks,
        )
        document.status = DocumentStatus.INDEXED
        document.error_message = None
        document.chunk_count = len(result.chunks)
        document.doc_metadata = result.metadata
        document.indexed_at = utcnow()
        await session.commit()


async def _mark_failed(
    session_factory: async_sessionmaker[AsyncSession], document_id: uuid.UUID, message: str
) -> None:
    """Set ``failed`` with a truncated, client-safe message (if the document still exists)."""
    async with session_factory() as session:
        document = await session.get(Document, document_id, with_for_update=True)
        if document is None:
            return
        document.status = DocumentStatus.FAILED
        document.error_message = message[:MAX_ERROR_MESSAGE_CHARS]
        await session.commit()


async def handle_ingest_job(
    payload: dict[str, Any], session_factory: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    """Job handler for ``JobKind.INGEST_DOCUMENT`` (payload ``{"document_id": ...}``)."""
    document_id = _parse_document_id(payload)
    target = await _start_processing(session_factory, document_id)
    if target is None:
        _logger.info("ingest_document_missing", document_id=str(document_id))
        return
    try:
        result = await _build_index(target, settings, session_factory)
    except _PermanentIngestionError as exc:
        await _mark_failed(session_factory, document_id, exc.message)
        raise PermanentJobError(exc.message) from None
    except ProviderError as exc:
        await _mark_failed(session_factory, document_id, exc.message)
        raise
    except Exception:
        _logger.exception("ingest_document_failed", document_id=str(document_id))
        await _mark_failed(session_factory, document_id, INTERNAL_FAILURE_MESSAGE)
        raise
    await _complete(session_factory, target, result)
    _logger.info(
        "ingest_document_indexed", document_id=str(document_id), chunk_count=len(result.chunks)
    )
