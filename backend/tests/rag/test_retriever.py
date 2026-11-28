"""Retriever service: defaults, top_k capping, thresholds and query validation."""

import uuid

import pytest

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.nodes.values import RetrievedChunk
from app.providers.embeddings.local_hash import LocalHashEmbeddingProvider
from app.rag.retriever import RetrievalParams, embed_query, resolve_top_k, retrieve
from app.rag.vector_store.base import ChunkRecord, SearchQuery, VectorStore
from tests.rag.factories import make_chunk


class _RecordingStore(VectorStore):
    def __init__(self, results: list[RetrievedChunk]) -> None:
        self.results = results
        self.queries: list[SearchQuery] = []

    async def replace_document_chunks(
        self,
        *,
        project_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
        chunks: list[ChunkRecord],
    ) -> None:
        raise AssertionError("not used")

    async def search(self, query: SearchQuery) -> list[RetrievedChunk]:
        self.queries.append(query)
        return self.results[: query.top_k]


async def test_retrieve_applies_defaults(settings: Settings) -> None:
    store = _RecordingStore([make_chunk("a")])
    project_id, kb_id = uuid.uuid4(), uuid.uuid4()
    result = await retrieve(
        query="q",
        query_embedding=[1.0],
        project_id=project_id,
        knowledge_base_id=kb_id,
        params=RetrievalParams(),
        vector_store=store,
        settings=settings,
    )
    [query] = store.queries
    assert query.top_k == settings.default_top_k
    assert query.score_threshold == settings.default_score_threshold
    assert (query.project_id, query.knowledge_base_id) == (project_id, kb_id)
    assert result.top_k == settings.default_top_k
    assert len(result.chunks) == 1


async def test_retrieve_passes_explicit_params_and_caps_top_k(settings: Settings) -> None:
    store = _RecordingStore([])
    result = await retrieve(
        query="q",
        query_embedding=[1.0],
        project_id=uuid.uuid4(),
        knowledge_base_id=uuid.uuid4(),
        params=RetrievalParams(
            top_k=settings.max_top_k + 100, score_threshold=0.42, metadata_filter={"a": 1}
        ),
        vector_store=store,
        settings=settings,
    )
    [query] = store.queries
    assert query.top_k == settings.max_top_k
    assert query.score_threshold == 0.42
    assert query.metadata_filter == {"a": 1}
    assert result.score_threshold == 0.42


def test_resolve_top_k_rejects_non_positive(settings: Settings) -> None:
    with pytest.raises(ValidationFailedError):
        resolve_top_k(0, settings)


async def test_embed_query_rejects_blank_queries() -> None:
    with pytest.raises(ValidationFailedError):
        await embed_query("   ", LocalHashEmbeddingProvider(16))
    assert len(await embed_query("hello", LocalHashEmbeddingProvider(16))) == 16
