"""PostgreSQL + pgvector implementation of :class:`VectorStore` (exact cosine search)."""

import uuid

from sqlalchemy import delete, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk, Document, DocumentStatus
from app.nodes.values import RetrievedChunk
from app.rag.vector_store.base import ChunkRecord, SearchQuery, VectorStore

SEARCHABLE_DOCUMENT_STATUSES = (DocumentStatus.INDEXED, DocumentStatus.PROCESSING)
"""Processing documents keep their previous chunks searchable until a reindex succeeds."""


class PgVectorStore(VectorStore):
    """Uses the ``chunks`` table; operates inside the given session's transaction."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the store to ``session``."""
        self._session = session

    async def replace_document_chunks(
        self,
        *,
        project_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
        chunks: list[ChunkRecord],
    ) -> None:
        """Delete existing chunks of the document and insert ``chunks``."""
        await self._session.execute(
            delete(Chunk).where(Chunk.document_id == document_id, Chunk.project_id == project_id)
        )
        if not chunks:
            return
        await self._session.execute(
            insert(Chunk),
            [
                {
                    "id": uuid.uuid4(),
                    "document_id": document_id,
                    "knowledge_base_id": knowledge_base_id,
                    "project_id": project_id,
                    "chunk_index": record.chunk_index,
                    "content": record.content,
                    "char_start": record.char_start,
                    "char_end": record.char_end,
                    "chunk_metadata": record.metadata,
                    "embedding": record.embedding,
                }
                for record in chunks
            ],
        )

    async def search(self, query: SearchQuery) -> list[RetrievedChunk]:
        """Cosine search (``<=>``) with score = 1 - distance, filtered in SQL before ranking."""
        distance = Chunk.embedding.cosine_distance(query.embedding)
        score = (1 - distance).label("score")
        statement = (
            select(
                Chunk.id,
                Chunk.document_id,
                Chunk.knowledge_base_id,
                Chunk.chunk_index,
                Chunk.content,
                Chunk.chunk_metadata,
                Document.filename,
                score,
            )
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.project_id == query.project_id,
                Chunk.knowledge_base_id == query.knowledge_base_id,
                Document.project_id == query.project_id,
                Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
                1 - distance >= query.score_threshold,
            )
        )
        for key, value in query.metadata_filter.items():
            statement = statement.where(
                or_(
                    Chunk.chunk_metadata.contains({key: value}),
                    Document.doc_metadata.contains({key: value}),
                )
            )
        statement = statement.order_by(distance, Chunk.id).limit(query.top_k)
        rows = (await self._session.execute(statement)).all()
        return [
            RetrievedChunk(
                chunk_id=row.id,
                document_id=row.document_id,
                knowledge_base_id=row.knowledge_base_id,
                document_name=row.filename,
                chunk_index=row.chunk_index,
                content=row.content,
                score=float(row.score),
                metadata=row.chunk_metadata,
            )
            for row in rows
        ]
