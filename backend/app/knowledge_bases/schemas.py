"""Request/response schemas for knowledge bases, documents, chunks and search."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import Field, model_validator

from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH, ApiModel, RequestModel
from app.db.models import DocumentStatus, KnowledgeBase
from app.rag.vector_store.base import MetadataFilter

MIN_CHUNK_SIZE = 100
MAX_CHUNK_SIZE = 8000
MAX_QUERY_CHARS = 4000
MIN_SCORE = -1.0
MAX_SCORE = 1.0
_KB_COLUMN_FIELDS = (
    "id",
    "project_id",
    "name",
    "description",
    "embedding_provider",
    "embedding_model",
    "embedding_dimension",
    "chunk_size",
    "chunk_overlap",
    "created_at",
    "updated_at",
)


class KnowledgeBaseCreate(RequestModel):
    """Create a knowledge base. Unset chunk/provider fields use settings defaults."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)
    chunk_size: int | None = Field(default=None, ge=MIN_CHUNK_SIZE, le=MAX_CHUNK_SIZE)
    chunk_overlap: int | None = Field(default=None, ge=0)
    embedding_provider: str | None = Field(default=None, min_length=1)


class KnowledgeBaseUpdate(RequestModel):
    """Rename / re-describe a knowledge base (chunking and embeddings are fixed)."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)


class KnowledgeBaseOut(ApiModel):
    """A knowledge base with document and chunk counts."""

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str
    embedding_provider: str
    embedding_model: str
    embedding_dimension: int
    chunk_size: int
    chunk_overlap: int
    document_count: int
    chunk_count: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(
        cls, knowledge_base: KnowledgeBase, *, document_count: int, chunk_count: int
    ) -> "KnowledgeBaseOut":
        """Build the response from the ORM row plus aggregate counts."""
        return cls.model_validate(
            {
                **{field: getattr(knowledge_base, field) for field in _KB_COLUMN_FIELDS},
                "document_count": document_count,
                "chunk_count": chunk_count,
            }
        )


class KnowledgeBaseList(ApiModel):
    """List wrapper."""

    items: list[KnowledgeBaseOut]


class DocumentOut(ApiModel):
    """A document and its ingestion status."""

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    status: DocumentStatus
    error_message: str | None
    metadata: dict[str, Any] = Field(validation_alias="doc_metadata")
    chunk_count: int
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None
    source_id: uuid.UUID | None = None
    source_url: str | None = None


class DocumentList(ApiModel):
    """List wrapper."""

    items: list[DocumentOut]


class ChunkOut(ApiModel):
    """A chunk without its embedding vector."""

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    char_start: int
    char_end: int
    metadata: dict[str, Any] = Field(validation_alias="chunk_metadata")


class ChunkList(ApiModel):
    """List wrapper."""

    items: list[ChunkOut]


class SearchRequest(RequestModel):
    """Similarity search over one knowledge base."""

    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)
    top_k: int | None = Field(default=None, ge=1)
    score_threshold: float | None = Field(default=None, ge=MIN_SCORE, le=MAX_SCORE)
    metadata_filter: MetadataFilter = Field(default_factory=dict)

    @model_validator(mode="after")
    def _query_not_blank(self) -> "SearchRequest":
        """Reject whitespace-only queries."""
        if not self.query.strip():
            raise ValueError("query must not be blank")
        return self
