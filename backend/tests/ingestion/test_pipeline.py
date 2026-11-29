"""Ingestion pipeline against PostgreSQL: success per format, failures, retries, reindex."""

import itertools
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderRateLimitedError
from app.db.models import Chunk, Document, DocumentStatus
from app.ingestion.pipeline import (
    EMPTY_DOCUMENT_MESSAGE,
    MISSING_FILE_MESSAGE,
    handle_ingest_job,
)
from app.ingestion.storage import get_storage
from app.jobs.contract import PermanentJobError
from app.providers.embeddings.local_hash import LocalHashEmbeddingProvider
from tests.ingestion.documents import make_docx, make_pdf
from tests.knowledge_bases.helpers import create_kb, create_project, upload_ok

pytestmark = pytest.mark.integration

LONG_TEXT = " ".join(f"Sentence number {i} explains the refund policy." for i in range(80))


async def _setup(client: httpx.AsyncClient, headers: dict[str, str], **kb: Any) -> tuple[str, str]:
    project_id = await create_project(client, headers)
    knowledge_base = await create_kb(
        client, headers, project_id, chunk_size=300, chunk_overlap=50, **kb
    )
    return project_id, knowledge_base["id"]


async def _document(
    session_factory: async_sessionmaker[AsyncSession], document_id: str
) -> Document:
    async with session_factory() as session:
        document = await session.get(Document, uuid.UUID(document_id))
        assert document is not None
        return document


async def _chunks(
    session_factory: async_sessionmaker[AsyncSession], document_id: str
) -> list[Chunk]:
    async with session_factory() as session:
        return list(
            await session.scalars(
                select(Chunk)
                .where(Chunk.document_id == uuid.UUID(document_id))
                .order_by(Chunk.chunk_index)
            )
        )


@pytest.mark.parametrize(
    ("filename", "data", "expected_text", "format_name"),
    [
        ("notes.txt", LONG_TEXT.encode(), "refund policy", "text"),
        (
            "guide.md",
            b"# Guide\n\nInstall it.\n\n## Usage\n\nRun it daily.",
            "Run it daily",
            "markdown",
        ),
        (
            "people.csv",
            b"name,role\nAda,Engineer\nBob,Designer\n",
            "name: Ada; role: Engineer",
            "csv",
        ),
        (
            "manual.docx",
            make_docx([("Setup", "Heading 1"), ("Plug it in.", None)]),
            "Plug it in",
            "docx",
        ),
        (
            "paper.pdf",
            make_pdf([["Page one about refunds."], ["Page two about returns."]]),
            "returns",
            "pdf",
        ),
    ],
)
async def test_ingest_success_per_format(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    filename: str,
    data: bytes,
    expected_text: str,
    format_name: str,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, filename, data)
    assert uploaded["status"] == "queued"

    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)

    document = await _document(session_factory, uploaded["id"])
    chunks = await _chunks(session_factory, uploaded["id"])
    assert document.status == DocumentStatus.INDEXED
    assert document.error_message is None
    assert document.indexed_at is not None
    assert document.chunk_count == len(chunks) > 0
    assert document.doc_metadata["format"] == format_name
    assert document.doc_metadata["filename"] == filename
    assert any(expected_text in chunk.content for chunk in chunks)
    assert all(len(chunk.embedding) == settings.local_hash_embedding_dimension for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    if format_name == "pdf":
        assert document.doc_metadata["page_count"] == 2
        assert chunks[-1].chunk_metadata["page_end"] == 2


async def test_long_document_produces_overlapping_chunks(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(
        client, auth_headers, project_id, kb_id, "long.txt", LONG_TEXT.encode()
    )
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    chunks = await _chunks(session_factory, uploaded["id"])
    assert len(chunks) > 5
    assert all(len(chunk.content) <= 300 for chunk in chunks)
    assert all(b.char_start < a.char_end for a, b in itertools.pairwise(chunks))


async def test_empty_document_fails_permanently_and_can_be_retried(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "blank.txt", b"  \n\t \n")
    with pytest.raises(PermanentJobError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    document = await _document(session_factory, uploaded["id"])
    assert document.status == DocumentStatus.FAILED
    assert document.error_message == EMPTY_DOCUMENT_MESSAGE
    assert await _chunks(session_factory, uploaded["id"]) == []

    response = await client.post(
        f"/api/v1/projects/{project_id}/knowledge-bases/{kb_id}/documents/{uploaded['id']}/reindex",
        headers=auth_headers,
    )
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "queued"
    assert response.json()["error_message"] is None


async def test_image_only_pdf_fails_as_empty(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "scan.pdf", make_pdf([[]]))
    with pytest.raises(PermanentJobError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    assert (
        await _document(session_factory, uploaded["id"])
    ).error_message == EMPTY_DOCUMENT_MESSAGE


async def test_provider_failure_is_retryable(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", b"some text")

    async def failing_embed(self: object, texts: list[str]) -> list[list[float]]:
        raise ProviderError("Embedding provider error (status 503)")

    monkeypatch.setattr(
        "app.providers.embeddings.local_hash.LocalHashEmbeddingProvider.embed", failing_embed
    )
    with pytest.raises(ProviderError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    document = await _document(session_factory, uploaded["id"])
    assert document.status == DocumentStatus.FAILED
    assert document.error_message == "Embedding provider error (status 503)"

    monkeypatch.undo()
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    assert (await _document(session_factory, uploaded["id"])).status == DocumentStatus.INDEXED


async def test_rate_limited_embedding_batch_is_waited_out(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", b"some text")
    original = LocalHashEmbeddingProvider.embed
    calls: list[int] = []

    async def flaky_embed(self: LocalHashEmbeddingProvider, texts: list[str]) -> list[list[float]]:
        calls.append(1)
        if len(calls) == 1:
            raise ProviderRateLimitedError("Embedding provider (Gemini) rate limit exceeded")
        return await original(self, texts)

    monkeypatch.setattr(LocalHashEmbeddingProvider, "embed", flaky_embed)
    fast = settings.model_copy(update={"embedding_rate_limit_wait_seconds": 0.0})
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, fast)
    assert (await _document(session_factory, uploaded["id"])).status == DocumentStatus.INDEXED
    assert len(calls) == 2


async def test_unexpected_error_stores_generic_message(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", b"some text")

    def boom(*_args: object) -> object:
        raise RuntimeError("internal detail /secret/path")

    monkeypatch.setattr("app.ingestion.pipeline.chunk_text", boom)
    with pytest.raises(RuntimeError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    document = await _document(session_factory, uploaded["id"])
    assert document.status == DocumentStatus.FAILED
    assert "secret" not in (document.error_message or "")


async def test_missing_file_fails_permanently(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", b"some text")
    document = await _document(session_factory, uploaded["id"])
    await get_storage(settings).delete(document.storage_key)
    with pytest.raises(PermanentJobError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    assert (await _document(session_factory, uploaded["id"])).error_message == MISSING_FILE_MESSAGE


async def test_reindex_replaces_chunks_atomically(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", LONG_TEXT.encode())
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    before = await _chunks(session_factory, uploaded["id"])
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    after = await _chunks(session_factory, uploaded["id"])
    assert [c.content for c in after] == [c.content for c in before]
    assert {c.id for c in after}.isdisjoint({c.id for c in before})
    assert (await _document(session_factory, uploaded["id"])).chunk_count == len(after)


async def test_failed_reindex_keeps_previous_chunks(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, kb_id = await _setup(client, auth_headers)
    uploaded = await upload_ok(client, auth_headers, project_id, kb_id, "a.txt", LONG_TEXT.encode())
    await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    before = await _chunks(session_factory, uploaded["id"])

    async def failing_embed(self: object, texts: list[str]) -> list[list[float]]:
        raise ProviderError("down")

    monkeypatch.setattr(
        "app.providers.embeddings.local_hash.LocalHashEmbeddingProvider.embed", failing_embed
    )
    with pytest.raises(ProviderError):
        await handle_ingest_job({"document_id": uploaded["id"]}, session_factory, settings)
    assert [c.id for c in await _chunks(session_factory, uploaded["id"])] == [c.id for c in before]


async def test_missing_document_and_bad_payload(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    await handle_ingest_job({"document_id": str(uuid.uuid4())}, session_factory, settings)
    with pytest.raises(PermanentJobError):
        await handle_ingest_job({"document_id": "not-a-uuid"}, session_factory, settings)
    with pytest.raises(PermanentJobError):
        await handle_ingest_job({}, session_factory, settings)
