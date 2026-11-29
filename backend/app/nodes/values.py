"""Typed values carried on edges, keyed by :class:`app.nodes.contract.PortType`.

Values are passed between nodes as plain JSON (``model_dump(mode="json")``) so they can
be traced and persisted; nodes re-validate inputs with these models.
"""

import uuid
from typing import Any

from pydantic import BaseModel


class KnowledgeBaseRef(BaseModel):
    """PortType.KNOWLEDGE_BASE value."""

    knowledge_base_id: uuid.UUID
    name: str


class RetrievedChunk(BaseModel):
    """One retrieved chunk with its similarity score and source reference."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    document_name: str
    chunk_index: int
    content: str
    score: float
    metadata: dict[str, Any] = {}


class RetrievalResult(BaseModel):
    """PortType.RETRIEVAL value."""

    query: str
    top_k: int
    score_threshold: float
    chunks: list[RetrievedChunk]


class PromptMessage(BaseModel):
    """A chat message in a rendered prompt."""

    role: str
    content: str


class CitationSource(BaseModel):
    """A numbered source made available to the model (label ``[n]``)."""

    label: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    score: float
    excerpt: str


class PromptValue(BaseModel):
    """PortType.PROMPT value: system instructions kept separate from untrusted context."""

    system: str
    messages: list[PromptMessage]
    sources: list[CitationSource] = []
    no_context: bool = False
    no_answer_text: str | None = None


class AnswerValue(BaseModel):
    """PortType.ANSWER value: generated text plus the sources it cited."""

    text: str
    citations: list[CitationSource] = []
    provider: str
    model: str
    finish_reason: str | None = None
    metadata: dict[str, Any] = {}  # e.g. agent ``steps`` (orchestration.agent)
