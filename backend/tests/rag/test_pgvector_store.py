"""pgvector store: ordering, scores, threshold, top_k, metadata filters, isolation."""

import math
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Document, DocumentStatus
from app.rag.vector_store.base import ChunkRecord, SearchQuery
from app.rag.vector_store.pgvector_store import PgVectorStore
from tests.knowledge_bases.helpers import create_kb, create_project, upload_ok

pytestmark = pytest.mark.integration


def _unit(*values: float) -> list[float]:
    norm = math.sqrt(sum(v * v for v in values))
    return [v / norm for v in values]


class _Fixture:
    def __init__(self, project_id: str, kb_id: str, document_id: str) -> None:
        self.project_id = uuid.UUID(project_id)
        self.kb_id = uuid.UUID(kb_id)
        self.document_id = uuid.UUID(document_id)


async def _document(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    *,
    project_id: str | None = None,
    kb_id: str | None = None,
    doc_metadata: dict[str, Any] | None = None,
    chunks: list[tuple[list[float], dict[str, Any]]],
    status: DocumentStatus = DocumentStatus.INDEXED,
) -> _Fixture:
    project_id = project_id or await create_project(client, headers)
    kb_id = kb_id or (await create_kb(client, headers, project_id))["id"]
    uploaded = await upload_ok(client, headers, project_id, kb_id, "doc.txt", b"text")
    fixture = _Fixture(project_id, kb_id, uploaded["id"])
    async with session_factory() as session:
        document = await session.get(Document, fixture.document_id)
        assert document is not None
        document.status = status
        document.doc_metadata = doc_metadata or {}
        await PgVectorStore(session).replace_document_chunks(
            project_id=fixture.project_id,
            knowledge_base_id=fixture.kb_id,
            document_id=fixture.document_id,
            chunks=[
                ChunkRecord(
                    chunk_index=index,
                    content=f"chunk {index}",
                    char_start=index,
                    char_end=index + 1,
                    embedding=embedding,
                    metadata=metadata,
                )
                for index, (embedding, metadata) in enumerate(chunks)
            ],
        )
        await session.commit()
    return fixture


async def _search(
    session_factory: async_sessionmaker[AsyncSession],
    fixture: _Fixture,
    embedding: list[float],
    *,
    top_k: int = 10,
    threshold: float = -1.0,
    metadata_filter: dict[str, Any] | None = None,
    project_id: uuid.UUID | None = None,
) -> list[Any]:
    async with session_factory() as session:
        return await PgVectorStore(session).search(
            SearchQuery(
                project_id=project_id or fixture.project_id,
                knowledge_base_id=fixture.kb_id,
                embedding=embedding,
                top_k=top_k,
                score_threshold=threshold,
                metadata_filter=metadata_filter or {},
            )
        )


async def test_search_orders_by_cosine_similarity(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    fixture = await _document(
        client,
        auth_headers,
        session_factory,
        chunks=[
            (_unit(0, 1, 0), {}),
            (_unit(1, 0, 0), {}),
            (_unit(1, 1, 0), {}),
            (_unit(-1, 0, 0), {}),
        ],
    )
    results = await _search(session_factory, fixture, _unit(1, 0, 0))
    assert [r.chunk_index for r in results] == [1, 2, 0, 3]
    assert math.isclose(results[0].score, 1.0, abs_tol=1e-6)
    assert math.isclose(results[1].score, math.sqrt(0.5), abs_tol=1e-6)
    assert math.isclose(results[3].score, -1.0, abs_tol=1e-6)
    assert results[0].document_name == "doc.txt"
    assert results[0].knowledge_base_id == fixture.kb_id


async def test_threshold_and_top_k(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    fixture = await _document(
        client,
        auth_headers,
        session_factory,
        chunks=[(_unit(1, 0, 0), {}), (_unit(1, 1, 0), {}), (_unit(0, 1, 0), {})],
    )
    above = await _search(session_factory, fixture, _unit(1, 0, 0), threshold=0.5)
    assert [r.chunk_index for r in above] == [0, 1]
    top_one = await _search(session_factory, fixture, _unit(1, 0, 0), top_k=1)
    assert [r.chunk_index for r in top_one] == [0]
    assert await _search(session_factory, fixture, _unit(1, 0, 0), threshold=1.01) == []


async def test_metadata_filters_apply_to_chunk_and_document_metadata(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    fixture = await _document(
        client,
        auth_headers,
        session_factory,
        doc_metadata={"format": "pdf", "filename": "doc.txt"},
        chunks=[(_unit(1, 0, 0), {"page_start": 1}), (_unit(1, 0.1, 0), {"page_start": 2})],
    )
    page_two = await _search(
        session_factory, fixture, _unit(1, 0, 0), metadata_filter={"page_start": 2}
    )
    assert [r.chunk_index for r in page_two] == [1]
    by_format = await _search(
        session_factory, fixture, _unit(1, 0, 0), metadata_filter={"format": "pdf"}
    )
    assert len(by_format) == 2
    combined = await _search(
        session_factory, fixture, _unit(1, 0, 0), metadata_filter={"format": "pdf", "page_start": 1}
    )
    assert [r.chunk_index for r in combined] == [0]
    none = await _search(
        session_factory, fixture, _unit(1, 0, 0), metadata_filter={"format": "docx"}
    )
    assert none == []


async def test_filters_apply_before_ranking(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A filtered-in but low-similarity chunk is still returned with top_k=1."""
    fixture = await _document(
        client,
        auth_headers,
        session_factory,
        chunks=[(_unit(1, 0, 0), {"tag": "a"}), (_unit(0, 1, 0), {"tag": "b"})],
    )
    results = await _search(
        session_factory, fixture, _unit(1, 0, 0), top_k=1, metadata_filter={"tag": "b"}
    )
    assert [r.chunk_index for r in results] == [1]


async def test_search_is_isolated_by_kb_and_project(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    first = await _document(client, auth_headers, session_factory, chunks=[(_unit(1, 0, 0), {})])
    same_project_other_kb = await _document(
        client,
        auth_headers,
        session_factory,
        project_id=str(first.project_id),
        chunks=[(_unit(1, 0, 0), {})],
    )
    results = await _search(session_factory, first, _unit(1, 0, 0))
    assert {r.document_id for r in results} == {first.document_id}
    other = await _search(session_factory, same_project_other_kb, _unit(1, 0, 0))
    assert {r.document_id for r in other} == {same_project_other_kb.document_id}
    wrong_project = await _search(session_factory, first, _unit(1, 0, 0), project_id=uuid.uuid4())
    assert wrong_project == []


async def test_failed_documents_are_not_searchable(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    fixture = await _document(
        client,
        auth_headers,
        session_factory,
        chunks=[(_unit(1, 0, 0), {})],
        status=DocumentStatus.FAILED,
    )
    assert await _search(session_factory, fixture, _unit(1, 0, 0)) == []
