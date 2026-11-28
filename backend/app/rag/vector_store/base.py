"""Vector store interface: chunk persistence and filtered similarity search.

Retrieval code depends only on this interface, never on pgvector directly.
"""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.nodes.values import RetrievedChunk

MetadataFilter = dict[str, str | int | float | bool]
"""Exact-match filter on chunk or document metadata keys."""


@dataclass(frozen=True)
class ChunkRecord:
    """A chunk ready to be stored with its embedding."""

    chunk_index: int
    content: str
    char_start: int
    char_end: int
    embedding: list[float]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SearchQuery:
    """A similarity search scoped to one knowledge base of one project."""

    project_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    embedding: list[float]
    top_k: int
    score_threshold: float
    metadata_filter: MetadataFilter = field(default_factory=dict)


class VectorStore(ABC):
    """Stores chunk embeddings and answers similarity queries.

    Scores are cosine similarities in ``[-1, 1]`` (higher is more similar). Tenant scope
    (project + knowledge base) and metadata filters are applied *before* ranking.
    """

    @abstractmethod
    async def replace_document_chunks(
        self,
        *,
        project_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
        chunks: list[ChunkRecord],
    ) -> None:
        """Replace all chunks of a document (within the caller's transaction)."""

    @abstractmethod
    async def search(self, query: SearchQuery) -> list[RetrievedChunk]:
        """Return up to ``top_k`` chunks scoring at least ``score_threshold``, best first."""
