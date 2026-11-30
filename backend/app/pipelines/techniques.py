"""Pure retrieval techniques: BM25, reciprocal rank fusion, MMR and context compression.

Everything here is deterministic and dependency-free so it is unit-testable and reusable by
the generated (exported) pipeline code.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

_TOKEN = re.compile(r"[\w₹%]+", re.UNICODE)
_SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "so",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "this",
        "to",
        "was",
        "we",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "you",
        "your",
    ]
)


@dataclass(frozen=True)
class Candidate:
    """A retrieved chunk moving through the pipeline (embedding optional)."""

    chunk_id: str
    document_id: str
    knowledge_base_id: str
    document_name: str
    chunk_index: int
    content: str
    score: float
    embedding: tuple[float, ...] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    sources: tuple[str, ...] = ()  # which searches found it (vector, keyword, query #n)

    def with_score(self, score: float) -> "Candidate":
        """Copy with a new score."""
        return replace(self, score=score)


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens without stopwords."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


def bm25_scores(
    query: str, documents: Sequence[str], k1: float = 1.5, b: float = 0.75
) -> list[float]:
    """Okapi BM25 of ``query`` against each document (IDF over ``documents`` themselves)."""
    tokenized = [tokenize(doc) for doc in documents]
    if not tokenized:
        return []
    n_docs = len(tokenized)
    avg_len = sum(len(doc) for doc in tokenized) / n_docs or 1.0
    doc_freq: Counter[str] = Counter()
    for doc in tokenized:
        doc_freq.update(set(doc))
    query_terms = tokenize(query)
    scores: list[float] = []
    for doc in tokenized:
        counts = Counter(doc)
        score = 0.0
        for term in query_terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (n_docs - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(doc) / avg_len))
        scores.append(score)
    return scores


def reciprocal_rank_fusion(rankings: Sequence[Sequence[Candidate]], k: int = 60) -> list[Candidate]:
    """Fuse ranked lists: score = Σ 1/(k + rank). Keeps the first copy of each chunk."""
    fused: dict[str, float] = {}
    first: dict[str, Candidate] = {}
    found_by: dict[str, list[str]] = {}
    for ranking in rankings:
        for rank, candidate in enumerate(ranking, start=1):
            fused[candidate.chunk_id] = fused.get(candidate.chunk_id, 0.0) + 1.0 / (k + rank)
            first.setdefault(candidate.chunk_id, candidate)
            found_by.setdefault(candidate.chunk_id, []).extend(candidate.sources)
    ordered = sorted(fused, key=lambda chunk_id: (-fused[chunk_id], chunk_id))
    return [
        replace(
            first[chunk_id],
            score=round(fused[chunk_id], 6),
            sources=tuple(dict.fromkeys(found_by[chunk_id])),
        )
        for chunk_id in ordered
    ]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity (0 for zero vectors)."""
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def maximal_marginal_relevance(
    query_embedding: Sequence[float],
    candidates: Sequence[Candidate],
    k: int,
    lambda_mult: float = 0.7,
) -> list[Candidate]:
    """Greedy MMR: lambda*sim(query, d) - (1-lambda)*max sim(d, selected). Needs embeddings.

    Candidates without an embedding keep their original order after the MMR picks.
    """
    with_vec = [c for c in candidates if c.embedding is not None]
    without_vec = [c for c in candidates if c.embedding is None]
    relevance = {c.chunk_id: cosine(query_embedding, c.embedding or ()) for c in with_vec}
    selected: list[Candidate] = []
    remaining = list(with_vec)
    while remaining and len(selected) < k:
        best: Candidate | None = None
        best_score = -math.inf
        for candidate in remaining:
            redundancy = max(
                (cosine(candidate.embedding or (), s.embedding or ()) for s in selected),
                default=0.0,
            )
            score = lambda_mult * relevance[candidate.chunk_id] - (1 - lambda_mult) * redundancy
            if score > best_score:
                best, best_score = candidate, score
        assert best is not None  # noqa: S101 - remaining is non-empty
        selected.append(best.with_score(round(best_score, 6)))
        remaining.remove(best)
    return (selected + without_vec)[:k]


def bm25_rerank(query: str, candidates: Sequence[Candidate]) -> list[Candidate]:
    """Order candidates by BM25 against the query (ties keep the incoming order)."""
    scores = bm25_scores(query, [c.content for c in candidates])
    order = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))
    return [candidates[i].with_score(round(scores[i], 4)) for i in order]


def compress(
    content: str, query: str, max_sentences: int = 6, min_chars: int = 600, window: int = 1
) -> str:
    """Keep the sentences sharing the most terms with the query plus their ``window`` followers.

    The followers matter for tables and label/value layouts where the label line matches the
    query but the value sits on the next line. Short chunks (``min_chars``) are kept whole.
    """
    if len(content) <= min_chars:
        return content
    sentences = [s.strip() for s in _SENTENCE.split(content) if s.strip()]
    if len(sentences) <= max_sentences:
        return content
    terms = set(tokenize(query))
    overlap = [len(terms & set(tokenize(s))) for s in sentences]
    best = [i for i in sorted(range(len(sentences)), key=lambda i: (-overlap[i], i)) if overlap[i]][
        :max_sentences
    ]
    if not best:
        return content
    keep = sorted({j for i in best for j in range(i, min(i + window + 1, len(sentences)))})
    return " … ".join(sentences[i] for i in keep)


def lexical_groundedness(answer: str, contexts: Sequence[str]) -> float:
    """Share of the answer's content words that appear in the contexts (0-1)."""
    answer_terms = {t for t in tokenize(re.sub(r"\[\d+\]", " ", answer)) if len(t) > 2}
    if not answer_terms:
        return 1.0
    context_terms = set(tokenize(" ".join(contexts)))
    return round(len(answer_terms & context_terms) / len(answer_terms), 3)
