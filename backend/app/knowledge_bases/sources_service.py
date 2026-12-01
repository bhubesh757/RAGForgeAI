"""Website sources: CRUD (Contract S) and the ``sync_source`` worker job.

A sync fetches pages one at a time through :func:`app.ingestion.web_fetch.iter_pages` (C's
SSRF-safe fetcher), turns each page into text, and upserts one document per page URL:

* unchanged content (same SHA-256 of the stored text) → skipped;
* changed content → file replaced and the document re-indexed in place;
* a page no longer returned by the site → its document is deleted.

Only extracted text is stored (never raw HTML); PDFs are stored as-is for the PDF parser.
Indexing runs inline, page by page, so memory stays bounded on a small instance.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any, cast
from urllib.parse import unquote, urlsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.core.net_guard import check_url_allowed
from app.db.base import utcnow
from app.db.models import Document, DocumentStatus, KbSource, Project, User
from app.db.models.knowledge import KbSourceStatus
from app.ingestion import web_fetch
from app.ingestion.html_extract import extract_text
from app.ingestion.pipeline import DOCUMENT_ID_KEY, handle_ingest_job
from app.ingestion.storage import build_document_key, get_storage
from app.jobs.contract import JobKind, PermanentJobError
from app.jobs.queue import enqueue_job
from app.knowledge_bases.service import get_accessible_knowledge_base
from app.knowledge_bases.sources_schemas import KbSourceCreate
from app.observability.logging import get_logger

SOURCE_ID_KEY = "source_id"
MAX_FILENAME_CHARS = 200
STALE_SYNC_AFTER = timedelta(minutes=30)
"""A ``syncing`` source untouched this long is treated as abandoned (e.g. a restart)."""
_PDF_TYPE = "application/pdf"
_TEXT_EXTENSION = ".md"
_TEXT_CONTENT_TYPE = "text/markdown"
_INTERNAL_ERROR = {"code": "internal_error", "message": "The sync failed; try again later."}
_EMPTY_PAGE = "empty_page"

_logger = get_logger(__name__)


class SourceExistsError(AppError):
    """The knowledge base already has a source for this URL."""

    status_code = 409
    code = "source_exists"


class SourceLimitError(AppError):
    """The knowledge base has the maximum number of sources."""

    status_code = 409
    code = "source_limit"


class SyncInProgressError(AppError):
    """This source (or another one in the organization) is already syncing."""

    status_code = 409
    code = "sync_in_progress"


# --------------------------------------------------------------------------------- CRUD
async def _get_source(
    session: AsyncSession, project_id: uuid.UUID, knowledge_base_id: uuid.UUID, source_id: uuid.UUID
) -> KbSource:
    source = await session.scalar(
        select(KbSource).where(
            KbSource.id == source_id,
            KbSource.project_id == project_id,
            KbSource.knowledge_base_id == knowledge_base_id,
        )
    )
    if source is None:
        raise NotFoundError("Source not found")
    return source


async def list_sources(
    session: AsyncSession, user: User, project_id: uuid.UUID, knowledge_base_id: uuid.UUID
) -> list[KbSource]:
    """Sources of a KB, oldest first."""
    knowledge_base = await get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    rows = await session.scalars(
        select(KbSource)
        .where(KbSource.knowledge_base_id == knowledge_base.id)
        .order_by(KbSource.created_at, KbSource.id)
    )
    return list(rows)


async def _queue_sync(session: AsyncSession, source: KbSource) -> None:
    source.status = KbSourceStatus.SYNCING
    source.last_error = None
    source.updated_at = utcnow()
    await session.flush()
    await enqueue_job(
        session, JobKind.SYNC_SOURCE, {SOURCE_ID_KEY: str(source.id)}, source.project_id
    )


async def create_source(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: KbSourceCreate,
    settings: Settings,
) -> KbSource:
    """Validate the URL (SSRF pre-check), create the source and queue its first sync."""
    knowledge_base = await get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    await check_url_allowed(body.url, settings)
    existing = await session.scalar(
        select(KbSource.id).where(
            KbSource.knowledge_base_id == knowledge_base.id, KbSource.url == body.url
        )
    )
    if existing is not None:
        raise SourceExistsError("This knowledge base already has a source for that URL")
    count = int(
        await session.scalar(
            select(func.count())
            .select_from(KbSource)
            .where(KbSource.knowledge_base_id == knowledge_base.id)
        )
        or 0
    )
    if count >= settings.web_sources_per_kb:
        raise SourceLimitError(
            f"A knowledge base can have at most {settings.web_sources_per_kb} website sources"
        )
    source = KbSource(
        project_id=knowledge_base.project_id,
        knowledge_base_id=knowledge_base.id,
        kind=body.kind,
        url=body.url,
        max_pages=min(body.max_pages, settings.web_source_max_pages),
        status=KbSourceStatus.SYNCING,
        page_count=0,
        created_by=user.id,
    )
    session.add(source)
    await session.flush()
    await _queue_sync(session, source)
    await session.refresh(source)
    return source


def _is_active_sync(source: KbSource) -> bool:
    return source.status == KbSourceStatus.SYNCING and (
        source.updated_at is None or utcnow() - source.updated_at < STALE_SYNC_AFTER
    )


async def sync_source(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    source_id: uuid.UUID,
) -> KbSource:
    """Queue a re-sync; one running sync per organization."""
    await get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    source = await _get_source(session, project_id, knowledge_base_id, source_id)
    if _is_active_sync(source):
        raise SyncInProgressError("This source is already syncing")
    others = await session.scalars(
        select(KbSource)
        .join(Project, Project.id == KbSource.project_id)
        .where(
            Project.organization_id == user.organization_id,
            KbSource.status == KbSourceStatus.SYNCING,
            KbSource.id != source.id,
        )
    )
    if any(_is_active_sync(other) for other in others):
        raise SyncInProgressError(
            "Another website source in your organization is syncing; try again when it finishes"
        )
    await _queue_sync(session, source)
    await session.refresh(source)
    return source


async def delete_source(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    source_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Delete the source and its documents/chunks (cascade), commit, then remove files."""
    await get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    source = await _get_source(session, project_id, knowledge_base_id, source_id)
    keys = list(
        await session.scalars(select(Document.storage_key).where(Document.source_id == source.id))
    )
    await session.delete(source)
    await session.commit()
    storage = get_storage(settings)
    for key in keys:
        try:
            await storage.delete(key)
        except OSError:
            _logger.warning("source_file_not_removed", source_id=str(source_id))


# ------------------------------------------------------------------------------ sync job
@dataclass
class _Report:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    failed: int = 0
    failures: list[dict[str, str]] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        return {
            "added": self.added,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "removed": self.removed,
            "failed": self.failed,
        }


@dataclass(frozen=True)
class _PageContent:
    data: bytes
    extension: str
    content_type: str
    filename: str


@dataclass(frozen=True)
class _Existing:
    document_id: uuid.UUID
    sha256: str
    status: str
    storage_key: str


def document_title(title: str | None, url: str) -> str:
    """Document name for a page: its ``<title>``, else the URL path (≤ 200 chars)."""
    name = (title or "").strip()
    if not name:
        parts = urlsplit(url)
        path = unquote(parts.path).strip("/")
        name = f"{parts.hostname or ''}/{path}".strip("/") if path else (parts.hostname or url)
    return name[:MAX_FILENAME_CHARS]


def page_content(page: web_fetch.FetchedPage) -> _PageContent | None:
    """Stored bytes for a page (``None`` when it has no readable text)."""
    media = page.content_type.split(";", 1)[0].strip().lower()
    if media == _PDF_TYPE:
        name = page.title or PurePosixPath(urlsplit(page.final_url).path).name
        return _PageContent(page.body, ".pdf", _PDF_TYPE, document_title(name, page.final_url))
    extracted = extract_text(page.body, page.content_type)
    if not extracted.text.strip():
        return None
    return _PageContent(
        extracted.text.encode("utf-8"),
        _TEXT_EXTENSION,
        _TEXT_CONTENT_TYPE,
        document_title(page.title or extracted.title, page.final_url),
    )


async def _start(
    session_factory: async_sessionmaker[AsyncSession], source_id: uuid.UUID
) -> tuple[KbSource, dict[str, _Existing]] | None:
    async with session_factory() as session:
        source = await session.get(KbSource, source_id)
        if source is None or source.status != KbSourceStatus.SYNCING:
            return None
        rows = await session.scalars(select(Document).where(Document.source_id == source.id))
        existing = {
            str(doc.source_url): _Existing(doc.id, doc.sha256, str(doc.status), doc.storage_key)
            for doc in rows
        }
        session.expunge(source)
        return source, existing


async def _source_exists(
    session_factory: async_sessionmaker[AsyncSession], source_id: uuid.UUID
) -> bool:
    async with session_factory() as session:
        return (
            await session.scalar(select(KbSource.id).where(KbSource.id == source_id))
        ) is not None


async def _store_page(
    source: KbSource,
    url: str,
    content: _PageContent,
    current: _Existing | None,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> uuid.UUID | None:
    """Save the page file and upsert its document as ``queued``; returns the document id."""
    storage = get_storage(settings)
    key = build_document_key(source.project_id, source.knowledge_base_id, content.extension)
    await storage.save(key, content.data)
    sha256 = hashlib.sha256(content.data).hexdigest()
    old_key: str | None = None
    try:
        async with session_factory() as session:
            if await session.get(KbSource, source.id) is None:
                await storage.delete(key)
                return None
            document = (
                await session.get(Document, current.document_id, with_for_update=True)
                if current is not None
                else None
            )
            if document is None:
                document = Document(
                    knowledge_base_id=source.knowledge_base_id,
                    project_id=source.project_id,
                    source_id=source.id,
                    source_url=url,
                    doc_metadata={},
                    chunk_count=0,
                )
                session.add(document)
            else:
                old_key = document.storage_key
            document.filename = content.filename
            document.content_type = content.content_type
            document.size_bytes = len(content.data)
            document.sha256 = sha256
            document.storage_key = key
            document.status = DocumentStatus.QUEUED
            document.error_message = None
            await session.flush()
            document_id = document.id
            await session.commit()
    except Exception:
        await storage.delete(key)
        raise
    if old_key and old_key != key:
        try:
            await storage.delete(old_key)
        except OSError:
            _logger.warning("source_page_old_file_not_removed", document_id=str(document_id))
    return document_id


async def _import_page(
    source: KbSource,
    page: web_fetch.FetchedPage,
    current: _Existing | None,
    report: _Report,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    url = page.final_url
    content = page_content(page)
    if content is None:
        report.failed += 1
        report.failures.append({"url": url, "code": _EMPTY_PAGE})
        return
    sha256 = hashlib.sha256(content.data).hexdigest()
    if (
        current is not None
        and current.sha256 == sha256
        and current.status == DocumentStatus.INDEXED
    ):
        report.unchanged += 1
        return
    document_id = await _store_page(source, url, content, current, session_factory, settings)
    if document_id is None:
        return
    try:
        await handle_ingest_job({DOCUMENT_ID_KEY: str(document_id)}, session_factory, settings)
    except Exception as exc:  # the document is marked failed with a client-safe message
        if not isinstance(exc, PermanentJobError):
            _logger.warning("source_page_index_failed", document_id=str(document_id))
        report.failed += 1
        report.failures.append({"url": url, "code": "index_failed"})
        return
    if current is None:
        report.added += 1
    else:
        report.updated += 1


async def _remove_vanished(
    source_id: uuid.UUID,
    vanished: list[_Existing],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> int:
    if not vanished:
        return 0
    async with session_factory() as session:
        documents = await session.scalars(
            select(Document).where(
                Document.source_id == source_id,
                Document.id.in_([item.document_id for item in vanished]),
            )
        )
        removed = list(documents)
        keys = [document.storage_key for document in removed]
        for document in removed:
            await session.delete(document)
        await session.commit()
    storage = get_storage(settings)
    for key in keys:
        try:
            await storage.delete(key)
        except OSError:
            _logger.warning("source_page_file_not_removed", source_id=str(source_id))
    return len(removed)


async def _finish(
    session_factory: async_sessionmaker[AsyncSession],
    source_id: uuid.UUID,
    *,
    report: _Report | None,
    error: dict[str, str] | None,
) -> None:
    async with session_factory() as session:
        source = await session.get(KbSource, source_id, with_for_update=True)
        if source is None:
            return
        source.status = KbSourceStatus.FAILED if error is not None else KbSourceStatus.IDLE
        source.last_error = error
        if report is not None:
            source.last_report = report.as_json()
        source.last_synced_at = utcnow()
        source.page_count = int(
            await session.scalar(
                select(func.count()).select_from(Document).where(Document.source_id == source_id)
            )
            or 0
        )
        await session.commit()


def _parse_source_id(payload: dict[str, Any]) -> uuid.UUID:
    try:
        return uuid.UUID(str(payload[SOURCE_ID_KEY]))
    except (KeyError, ValueError):
        raise PermanentJobError("Invalid sync_source payload") from None


async def _sync(
    source: KbSource,
    existing: dict[str, _Existing],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> tuple[_Report, dict[str, str] | None]:
    report = _Report()
    seen: set[str] = set()
    processed: set[str] = set()
    first = True
    kind = cast(web_fetch.SourceKind, str(source.kind))
    max_pages = min(source.max_pages, settings.web_source_max_pages)
    async for result in web_fetch.iter_pages(source.url, kind, max_pages, settings):
        if first:
            first = False
            if result.error is not None:
                return report, {"code": result.error.code, "message": result.error.message}
        seen.add(result.url)  # a page that failed transiently keeps its previous copy
        if result.error is not None or result.page is None:
            report.failed += 1
            continue
        url = result.page.final_url
        seen.add(url)
        if url in processed:  # two links (or a redirect) led to the same page
            continue
        processed.add(url)
        if not await _source_exists(session_factory, source.id):
            return report, None
        current = existing.get(url) or existing.get(result.url)
        await _import_page(source, result.page, current, report, session_factory, settings)
    if first:
        return report, {"code": "no_pages", "message": "No pages were found at this URL"}
    vanished = [item for url, item in existing.items() if url not in seen]
    report.removed = await _remove_vanished(source.id, vanished, session_factory, settings)
    return report, None


async def handle_sync_source_job(
    payload: dict[str, Any], session_factory: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    """Job handler for ``JobKind.SYNC_SOURCE`` (payload ``{"source_id": ...}``)."""
    source_id = _parse_source_id(payload)
    started = await _start(session_factory, source_id)
    if started is None:
        _logger.info("sync_source_skipped", source_id=str(source_id))
        return
    source, existing = started
    try:
        report, error = await _sync(source, existing, session_factory, settings)
    except AppError as exc:
        await _finish(
            session_factory,
            source_id,
            report=None,
            error={"code": exc.code, "message": exc.message},
        )
        return
    except Exception:
        _logger.exception("sync_source_failed", source_id=str(source_id))
        await _finish(session_factory, source_id, report=None, error=dict(_INTERNAL_ERROR))
        return
    await _finish(session_factory, source_id, report=report, error=error)
    _logger.info("sync_source_finished", source_id=str(source_id), **report.as_json())
