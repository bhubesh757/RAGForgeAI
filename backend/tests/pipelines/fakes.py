"""TEST-ONLY fakes for the pipeline graph: deterministic embeddings, searches and LLMs."""

import hashlib
import json
import uuid
from dataclasses import replace
from typing import Any

from app.pipelines.graph import PipelineDeps
from app.pipelines.techniques import Candidate, tokenize
from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse

DIM = 16


def vec(text: str) -> list[float]:
    """Bag-of-words hashing vector (deterministic)."""
    out = [0.0] * DIM
    for token in tokenize(text):
        out[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0  # noqa: S324
    return out


def make_candidate(
    content: str, index: int = 0, *, source: str = "vector", score: float = 0.5
) -> Candidate:
    """A candidate with a stable id per content."""
    chunk_id = uuid.uuid5(uuid.NAMESPACE_URL, content)
    return Candidate(
        chunk_id=str(chunk_id),
        document_id=str(uuid.uuid5(uuid.NAMESPACE_URL, "doc")),
        knowledge_base_id=str(uuid.uuid5(uuid.NAMESPACE_URL, "kb")),
        document_name="doc.txt",
        chunk_index=index,
        content=content,
        score=score,
        embedding=tuple(vec(content)),
        sources=(source,),
    )


CORPUS = [
    "Refunds are available within 30 days of purchase. Contact support to start a refund.",
    "Shipping takes two business days. Orders ship from the Bengaluru warehouse.",
    "Warranty: the Kaveri pump KV-4471 is covered for one year against defects.",
    "The office is closed on public holidays. Support hours are 9 to 5.",
]


class FakeLLM(LLMProvider):
    """Canned JSON per helper prompt; records every request."""

    provider_id = "fake"
    display_name = "Fake"
    supports_temperature = True

    def __init__(self, *, local_demo: bool = False, grading: list[list[int]] | None = None):
        self.local_demo = local_demo
        self.requests: list[LLMRequest] = []
        self.grading = list(grading or [])

    @property
    def models(self) -> list[str]:
        return ["fake-1"]

    @property
    def default_model(self) -> str:
        return "fake-1"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        system = request.system
        if "different search queries" in system or "sub-questions" in system:
            text = json.dumps({"queries": ["refund policy", "money back"]})
        elif "Write a short factual passage" in system:
            text = "Refunds are available within 30 days of purchase."
        elif "Score how useful" in system:
            listing = request.messages[-1].content
            count = listing.count("\n[") + 1
            text = json.dumps({"scores": [count - i for i in range(count)]})
        elif "Decide which passages" in system:
            relevant = self.grading.pop(0) if self.grading else [0, 1]
            text = json.dumps({"relevant": relevant})
        elif "Rewrite the search query" in system:
            text = "refund policy purchase"
        elif "Rate from 0 to 1" in system or "Rate from 0 to 1" in system:
            text = json.dumps({"score": 0.9})
        else:
            text = "Refunds are available within 30 days of purchase [1]."
        return LLMResponse(text=text, model="fake-1", finish_reason="stop")


def make_deps(
    llm: LLMProvider | None = None,
    corpus: list[str] | None = None,
    events: list[dict[str, Any]] | None = None,
    counters: dict[str, int] | None = None,
) -> PipelineDeps:
    """Deps over an in-memory corpus: vector = cosine on hash vectors, keyword = term overlap."""
    from app.pipelines.techniques import bm25_scores, cosine

    documents = [
        make_candidate(text, i) for i, text in enumerate(CORPUS if corpus is None else corpus)
    ]
    stats = counters if counters is not None else {}

    async def embed(text: str) -> list[float]:
        stats["embed"] = stats.get("embed", 0) + 1
        return vec(text)

    async def vector_search(embedding: list[float], k: int, source: str) -> list[Candidate]:
        stats["vector"] = stats.get("vector", 0) + 1
        ranked = sorted(documents, key=lambda c: -cosine(embedding, c.embedding or ()))
        return [
            replace(c, score=cosine(embedding, c.embedding or ()), sources=(source,))
            for c in ranked[:k]
        ]

    async def keyword_search(query: str, k: int, source: str) -> list[Candidate]:
        stats["keyword"] = stats.get("keyword", 0) + 1
        scores = bm25_scores(query, [c.content for c in documents])
        ranked = sorted(zip(scores, documents, strict=True), key=lambda p: -p[0])
        return [replace(c, score=s, sources=(source,)) for s, c in ranked[:k] if s > 0]

    async def emit(event: dict[str, Any]) -> None:
        if events is not None:
            events.append(event)

    return PipelineDeps(
        embed=embed,
        vector_search=vector_search,
        keyword_search=keyword_search,
        llm=llm or FakeLLM(),
        model="fake-1",
        emit=emit,
    )
