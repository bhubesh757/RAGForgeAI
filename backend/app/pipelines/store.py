"""Database access for code pipelines: pgvector similarity and PostgreSQL full-text search.

Both searches are tenant-scoped (project + knowledge base) and return chunk embeddings so
later stages (MMR) can compare candidates without another round trip.
"""

import uuid
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk, Document
from app.pipelines.techniques import Candidate
from app.rag.vector_store.pgvector_store import SEARCHABLE_DOCUMENT_STATUSES

MAX_QUERY_TERMS = 32
FTS_CONFIG = "simple"  # language-neutral: works for English, Hindi, Tamil and SKUs alike


def _base(project_id: uuid.UUID, knowledge_base_id: uuid.UUID, *extra: Any) -> Select[Any]:
    return (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.knowledge_base_id,
            Chunk.chunk_index,
            Chunk.content,
            Chunk.chunk_metadata,
            Chunk.embedding,
            Document.filename,
            *extra,
        )
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.project_id == project_id,
            Chunk.knowledge_base_id == knowledge_base_id,
            Document.project_id == project_id,
            Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
        )
    )


def _candidate(row: Any, score: float, source: str) -> Candidate:
    embedding = row.embedding
    return Candidate(
        chunk_id=str(row.id),
        document_id=str(row.document_id),
        knowledge_base_id=str(row.knowledge_base_id),
        document_name=row.filename,
        chunk_index=row.chunk_index,
        content=row.content,
        score=round(score, 6),
        embedding=tuple(float(x) for x in embedding) if embedding is not None else None,
        metadata=dict(row.chunk_metadata or {}),
        sources=(source,),
    )


async def vector_search(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    embedding: list[float],
    limit: int,
    score_threshold: float,
    source: str = "vector",
) -> list[Candidate]:
    """Cosine similarity search (score = 1 - cosine distance), best first."""
    distance = Chunk.embedding.cosine_distance(embedding)
    statement = (
        _base(project_id, knowledge_base_id, (1 - distance).label("score"))
        .where(1 - distance >= score_threshold)
        .order_by(distance, Chunk.id)
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()
    return [_candidate(row, float(row.score), source) for row in rows]


async def keyword_search(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    query: str,
    limit: int,
    source: str = "keyword",
) -> list[Candidate]:
    """Full-text search ranked by ``ts_rank_cd``; any query term may match (OR semantics)."""
    terms = list(
        dict.fromkeys(
            cleaned.lower()
            for raw in query.split()
            if (cleaned := "".join(c for c in raw if c.isalnum() or c in "-_").strip("-_"))
        )
    )[:MAX_QUERY_TERMS]
    if not terms:
        return []
    # OR the words so long natural-language questions still match partially.
    tsquery = func.to_tsquery(FTS_CONFIG, " | ".join(f"'{term}'" for term in terms))
    document = func.to_tsvector(FTS_CONFIG, Chunk.content)
    rank = func.ts_rank_cd(document, tsquery).label("score")
    statement = (
        _base(project_id, knowledge_base_id, rank)
        .where(document.op("@@")(tsquery))
        .order_by(rank.desc(), Chunk.id)
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()
    return [_candidate(row, float(row.score), source) for row in rows]
