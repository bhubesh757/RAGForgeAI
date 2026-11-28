"""Builders for retrieval values used across RAG and node tests."""

import uuid

from app.nodes.values import RetrievalResult, RetrievedChunk


def make_chunk(
    content: str, *, score: float = 0.8, name: str = "doc.txt", index: int = 0
) -> RetrievedChunk:
    """A retrieved chunk with random ids."""
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        knowledge_base_id=uuid.uuid4(),
        document_name=name,
        chunk_index=index,
        content=content,
        score=score,
    )


def make_retrieval(*contents: str, query: str = "question?") -> RetrievalResult:
    """A retrieval result whose chunks have descending scores."""
    chunks = [
        make_chunk(content, score=0.9 - position * 0.1, index=position)
        for position, content in enumerate(contents)
    ]
    return RetrievalResult(query=query, top_k=5, score_threshold=0.0, chunks=chunks)
