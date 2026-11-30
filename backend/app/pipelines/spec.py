"""Pipeline specification: which RAG techniques a code pipeline uses."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class QueryStrategy(StrEnum):
    """How the user question is turned into search queries."""

    NONE = "none"
    MULTI_QUERY = "multi_query"  # LLM writes alternative phrasings; results are fused
    HYDE = "hyde"  # LLM writes a hypothetical answer that is embedded instead
    DECOMPOSE = "decompose"  # LLM splits a compound question into sub-questions


class RetrievalMode(StrEnum):
    """Which index is searched."""

    VECTOR = "vector"  # pgvector cosine similarity
    KEYWORD = "keyword"  # PostgreSQL full-text search (ts_rank_cd)
    HYBRID = "hybrid"  # both, fused with reciprocal rank fusion


class RerankMode(StrEnum):
    """Second-stage ordering of the fused candidates."""

    NONE = "none"
    BM25 = "bm25"  # lexical BM25 over the candidate set
    LLM = "llm"  # LLM scores each candidate 0-10 for relevance


class PipelineSpec(BaseModel):
    """Every knob of a code RAG pipeline. Unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    query_strategy: QueryStrategy = QueryStrategy.NONE
    num_queries: int = Field(default=3, ge=2, le=5, description="Queries for multi-query")
    retrieval: RetrievalMode = RetrievalMode.VECTOR
    candidate_k: int = Field(default=20, ge=1, le=100, description="Candidates per search")
    top_k: int = Field(default=5, ge=1, le=20, description="Chunks given to the LLM")
    score_threshold: float = Field(default=0.0, ge=-1.0, le=1.0)
    rrf_k: int = Field(default=60, ge=1, le=1000, description="Reciprocal rank fusion constant")
    mmr: bool = Field(default=False, description="Maximal marginal relevance diversification")
    mmr_lambda: float = Field(default=0.7, ge=0.0, le=1.0)
    rerank: RerankMode = RerankMode.NONE
    grade_documents: bool = Field(
        default=False, description="Corrective RAG: grade chunks, rewrite the query if weak"
    )
    max_rewrites: int = Field(default=1, ge=0, le=3)
    min_relevant: int = Field(default=1, ge=1, le=10)
    compress_context: bool = Field(
        default=False, description="Keep only the sentences of each chunk that match the query"
    )
    self_check: bool = Field(default=False, description="Groundedness check of the answer")
    system_prompt: str = Field(
        default=(
            "You answer questions using only the numbered sources. Cite sources as [n]. "
            "If the sources do not contain the answer, say you don't know."
        ),
        max_length=4000,
    )
    provider: str | None = Field(default=None, description="LLM provider (default: automatic)")
    model: str | None = None
    credential: str | None = None
    max_tokens: int = Field(default=1024, ge=64, le=8192)


class PipelinePreset(BaseModel):
    """A named, documented spec offered in the gallery."""

    id: str
    name: str
    description: str
    techniques: list[str]
    spec: PipelineSpec


PRESETS: tuple[PipelinePreset, ...] = (
    PipelinePreset(
        id="naive-similarity",
        name="Naive similarity RAG",
        description="Embed the question, take the top-k cosine matches, answer with citations.",
        techniques=["similarity search"],
        spec=PipelineSpec(),
    ),
    PipelinePreset(
        id="hybrid-rrf",
        name="Hybrid search + RRF",
        description=(
            "Vector and full-text search run in parallel and are merged with reciprocal rank "
            "fusion, so exact terms (SKUs, names, numbers) are not missed."
        ),
        techniques=["similarity search", "keyword search", "RRF"],
        spec=PipelineSpec(retrieval=RetrievalMode.HYBRID, rerank=RerankMode.BM25),
    ),
    PipelinePreset(
        id="multi-query-mmr",
        name="Multi-query + MMR",
        description=(
            "An LLM rewrites the question several ways; results are fused and diversified with "
            "maximal marginal relevance to avoid near-duplicate chunks."
        ),
        techniques=["multi-query", "similarity search", "RRF", "MMR"],
        spec=PipelineSpec(query_strategy=QueryStrategy.MULTI_QUERY, mmr=True),
    ),
    PipelinePreset(
        id="hyde",
        name="HyDE",
        description=(
            "The LLM drafts a hypothetical answer; its embedding finds passages that look like "
            "answers rather than questions."
        ),
        techniques=["HyDE", "similarity search"],
        spec=PipelineSpec(query_strategy=QueryStrategy.HYDE),
    ),
    PipelinePreset(
        id="corrective-rag",
        name="Corrective RAG (CRAG)",
        description=(
            "Hybrid retrieval, LLM reranking and document grading; when too few chunks are "
            "relevant the query is rewritten and retrieval loops."
        ),
        techniques=["hybrid", "RRF", "LLM rerank", "grading", "query rewrite loop"],
        spec=PipelineSpec(
            retrieval=RetrievalMode.HYBRID,
            rerank=RerankMode.LLM,
            grade_documents=True,
            max_rewrites=1,
        ),
    ),
    PipelinePreset(
        id="advanced-self-rag",
        name="Advanced: everything on",
        description=(
            "Multi-query → hybrid search → RRF → MMR → BM25 rerank → grading loop → context "
            "compression → answer → groundedness self-check."
        ),
        techniques=[
            "multi-query",
            "hybrid",
            "RRF",
            "MMR",
            "BM25",
            "grading",
            "compression",
            "self-check",
        ],
        spec=PipelineSpec(
            query_strategy=QueryStrategy.MULTI_QUERY,
            retrieval=RetrievalMode.HYBRID,
            mmr=True,
            rerank=RerankMode.BM25,
            grade_documents=True,
            compress_context=True,
            self_check=True,
        ),
    ),
)


def get_preset(preset_id: str) -> PipelinePreset | None:
    """The preset with ``preset_id`` or None."""
    return next((preset for preset in PRESETS if preset.id == preset_id), None)
