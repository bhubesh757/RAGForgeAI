"""Knowledge base, document and chunk models (chunks carry pgvector embeddings)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DocumentStatus(StrEnum):
    """Document ingestion lifecycle."""

    QUEUED = "queued"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETED = "deleted"


class KnowledgeBase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A collection of documents sharing one chunking + embedding configuration."""

    __tablename__ = "knowledge_bases"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    embedding_provider: Mapped[str] = mapped_column(String(100))
    embedding_model: Mapped[str] = mapped_column(String(200))
    embedding_dimension: Mapped[int] = mapped_column(Integer)
    chunk_size: Mapped[int] = mapped_column(Integer)
    chunk_overlap: Mapped[int] = mapped_column(Integer)


class KbSourceKind(StrEnum):
    """How a website source discovers pages."""

    PAGE = "page"
    SITEMAP = "sitemap"
    CRAWL = "crawl"


class KbSourceStatus(StrEnum):
    """Website source sync state."""

    IDLE = "idle"
    SYNCING = "syncing"
    FAILED = "failed"


class KbSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A website (page, sitemap or same-path crawl) whose pages are imported into a KB (v0.5)."""

    __tablename__ = "kb_sources"
    __table_args__ = (UniqueConstraint("knowledge_base_id", "url"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[KbSourceKind] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(Text)
    max_pages: Mapped[int] = mapped_column(Integer)
    status: Mapped[KbSourceStatus] = mapped_column(String(20), default=KbSourceStatus.IDLE)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    last_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An uploaded source file (or an imported web page) and its ingestion status."""

    __tablename__ = "documents"
    __table_args__ = (
        Index(
            "uq_documents_source_id_source_url",
            "source_id",
            "source_url",
            unique=True,
            postgresql_where=text("source_id IS NOT NULL"),
        ),
    )

    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(500))
    status: Mapped[DocumentStatus] = mapped_column(String(20), default=DocumentStatus.QUEUED)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("kb_sources.id", ondelete="CASCADE"), nullable=True, index=True
    )
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)


class Chunk(UUIDPrimaryKeyMixin, Base):
    """A chunk of document text with its embedding.

    The ``embedding`` column is dimension-less so knowledge bases may use different
    embedding models; every query filters by ``knowledge_base_id`` (one dimension per KB).
    """

    __tablename__ = "chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index"),)

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer)
    char_end: Mapped[int] = mapped_column(Integer)
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
    embedding: Mapped[list[float]] = mapped_column(Vector())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
