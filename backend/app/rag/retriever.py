"""Retrieval service: embeds a query and searches a knowledge base via the vector store."""

import uuid
from dataclasses import dataclass, field

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.nodes.values import RetrievalResult
from app.providers.embeddings.base import EmbeddingProvider
from app.rag.vector_store.base import MetadataFilter, SearchQuery, VectorStore


@dataclass(frozen=True)
class RetrievalParams:
    """Caller-chosen retrieval parameters; ``None`` means "use the settings default"."""

    top_k: int | None = None
    score_threshold: float | None = None
    metadata_filter: MetadataFilter = field(default_factory=dict)


def resolve_top_k(requested: int | None, settings: Settings) -> int:
    """Apply the default and cap at ``settings.max_top_k``."""
    top_k = settings.default_top_k if requested is None else requested
    if top_k < 1:
        raise ValidationFailedError("top_k must be at least 1")
    return min(top_k, settings.max_top_k)


def resolve_score_threshold(requested: float | None, settings: Settings) -> float:
    """Apply the default score threshold."""
    return settings.default_score_threshold if requested is None else requested


async def embed_query(query: str, provider: EmbeddingProvider) -> list[float]:
    """Embed a (validated, non-blank) query string."""
    if not query.strip():
        raise ValidationFailedError("Query must not be empty")
    [vector] = await provider.embed([query])
    return vector


async def retrieve(
    *,
    query: str,
    query_embedding: list[float],
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    params: RetrievalParams,
    vector_store: VectorStore,
    settings: Settings,
) -> RetrievalResult:
    """Search the knowledge base and package the result with the effective parameters.

    Embedding happens separately (:func:`embed_query`) so callers do not hold a database
    session open while waiting on an external embedding provider.
    """
    top_k = resolve_top_k(params.top_k, settings)
    score_threshold = resolve_score_threshold(params.score_threshold, settings)
    chunks = await vector_store.search(
        SearchQuery(
            project_id=project_id,
            knowledge_base_id=knowledge_base_id,
            embedding=query_embedding,
            top_k=top_k,
            score_threshold=score_threshold,
            metadata_filter=params.metadata_filter,
        )
    )
    return RetrievalResult(query=query, top_k=top_k, score_threshold=score_threshold, chunks=chunks)
