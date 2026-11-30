"""Compile a :class:`PipelineSpec` into a LangGraph ``StateGraph`` and run it with tracing.

Topology (optional stages appear only when the spec enables them)::

    analyze_query → [expand_query] → retrieve_vector ┐
                                   → retrieve_keyword ┴→ fuse_rrf → [mmr] → [rerank]
      → [grade_documents ⇢ rewrite_query ⇢ retrieve_*] → [compress_context] → generate
      → [self_check] → END

The compiled graph's own topology (``get_graph()``) is exported to the frontend, so what
the UI draws is exactly what LangGraph executes.
"""

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.json_extract import extract_json
from app.nodes.values import CitationSource, PromptMessage, RetrievalResult, RetrievedChunk
from app.pipelines import techniques
from app.pipelines.spec import PipelineSpec, QueryStrategy, RerankMode, RetrievalMode
from app.pipelines.techniques import Candidate
from app.providers.llm.base import LLMProvider, LLMRequest
from app.rag.citations import extract_citations
from app.rag.prompt_builder import (
    DEFAULT_NO_ANSWER_TEXT,
    DEFAULT_TEMPLATE,
    NoAnswerBehavior,
    build_prompt,
)

PREVIEW_CHARS = 180
HELPER_MAX_TOKENS = 512
LLM_RERANK_LIMIT = 12
GROUNDED_THRESHOLD = 0.6

EmbedFn = Callable[[str], Awaitable[list[float]]]
VectorSearchFn = Callable[[list[float], int, str], Awaitable[list[Candidate]]]
KeywordSearchFn = Callable[[str, int, str], Awaitable[list[Candidate]]]
EmitFn = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass(frozen=True)
class StageInfo:
    """How a graph node is labelled and explained in the UI."""

    label: str
    technique: str
    description: str


STAGES: dict[str, StageInfo] = {
    "analyze_query": StageInfo(
        "Analyze query", "normalize", "Cleans the question and seeds the query list."
    ),
    "expand_query": StageInfo(
        "Expand query",
        "multi-query / HyDE / decompose",
        "The LLM writes alternative queries, a hypothetical answer, or sub-questions.",
    ),
    "retrieve_vector": StageInfo(
        "Similarity search",
        "pgvector cosine",
        "Embeds every query and finds the nearest chunks by cosine similarity.",
    ),
    "retrieve_keyword": StageInfo(
        "Keyword search",
        "PostgreSQL full-text",
        "Full-text search ranked by ts_rank_cd; catches exact terms, SKUs and numbers.",
    ),
    "fuse_rrf": StageInfo(
        "Reciprocal rank fusion",
        "RRF",
        "Merges every ranked list: score = Σ 1/(k + rank); de-duplicates chunks.",
    ),
    "mmr": StageInfo(
        "MMR diversify",
        "maximal marginal relevance",
        "Picks relevant chunks that are not near-duplicates of each other.",
    ),
    "rerank": StageInfo(
        "Rerank", "BM25 / LLM", "Second-stage ordering of the candidates against the question."
    ),
    "grade_documents": StageInfo(
        "Grade documents",
        "corrective RAG",
        "Keeps only relevant chunks; too few relevant → rewrite the query and search again.",
    ),
    "rewrite_query": StageInfo(
        "Rewrite query", "query rewriting", "Rewrites the question for better recall."
    ),
    "compress_context": StageInfo(
        "Compress context",
        "contextual compression",
        "Keeps only the sentences of each chunk that match the question.",
    ),
    "generate": StageInfo(
        "Generate answer", "LLM + citations", "Answers from the numbered sources with [n] cites."
    ),
    "self_check": StageInfo(
        "Self-check",
        "groundedness",
        "Scores how well the answer is supported by the sources.",
    ),
}


class PipelineState(TypedDict, total=False):
    """State flowing through the graph (LangGraph merges each node's partial update)."""

    question: str
    queries: list[str]
    hyde_document: str | None
    question_embedding: list[float] | None
    vector_hits: list[list[Candidate]]
    keyword_hits: list[list[Candidate]]
    candidates: list[Candidate]
    documents: list[Candidate]
    rewrites: int
    relevant_count: int
    answer: str
    citations: list[CitationSource]
    finish_reason: str | None
    model: str
    groundedness: float | None
    grounded: bool | None


@dataclass
class PipelineDeps:
    """Side-effecting capabilities injected into the graph (fakes in tests)."""

    embed: EmbedFn
    vector_search: VectorSearchFn
    keyword_search: KeywordSearchFn
    llm: LLMProvider
    model: str
    emit: EmitFn | None = None


def _preview(candidates: list[Candidate], limit: int = 8) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": c.chunk_id,
            "document_name": c.document_name,
            "chunk_index": c.chunk_index,
            "score": c.score,
            "found_by": list(c.sources),
            "excerpt": c.content[:PREVIEW_CHARS],
        }
        for c in candidates[:limit]
    ]


class _Pipeline:
    """Node implementations bound to one spec and one set of dependencies."""

    def __init__(self, spec: PipelineSpec, deps: PipelineDeps) -> None:
        self.spec = spec
        self.deps = deps
        self.helpers_available = not deps.llm.local_demo

    # ---------------------------------------------------------------- helpers
    async def _ask(self, system: str, prompt: str, max_tokens: int = HELPER_MAX_TOKENS) -> str:
        response = await self.deps.llm.generate(
            LLMRequest(
                model=self.deps.model,
                system=system,
                messages=[PromptMessage(role="user", content=prompt)],
                max_tokens=max_tokens,
                temperature=0.0 if self.deps.llm.supports_temperature else None,
            )
        )
        return response.text

    async def _ask_json(self, system: str, prompt: str) -> Any:
        try:
            return extract_json(await self._ask(system, prompt))
        except ValueError:
            return None

    # ------------------------------------------------------------------ nodes
    async def analyze_query(self, state: PipelineState) -> dict[str, Any]:
        question = " ".join(state["question"].split())
        return {"question": question, "queries": [question], "rewrites": 0}

    async def expand_query(self, state: PipelineState) -> dict[str, Any]:
        question = state["question"]
        strategy = self.spec.query_strategy
        if not self.helpers_available:
            keywords = " ".join(techniques.tokenize(question))
            queries = [question] + ([keywords] if keywords and keywords != question else [])
            return {"queries": queries, "hyde_document": None, "note": "heuristic (no LLM)"}
        if strategy is QueryStrategy.HYDE:
            passage = await self._ask(
                "Write a short factual passage (3-5 sentences) that would answer the question, "
                "as it might appear in a company document. No preamble.",
                question,
            )
            return {"queries": [question], "hyde_document": passage.strip() or None}
        if strategy is QueryStrategy.DECOMPOSE:
            instruction = (
                "Split the question into at most {n} self-contained sub-questions. "
                'Reply with JSON only: {{"queries": ["..."]}}'
            )
        else:
            instruction = (
                "Write {n} different search queries that would find documents answering the "
                "question (synonyms, other phrasings, key terms). Use only names and facts that "
                "appear in the question; never add company names, years or details. "
                'Reply with JSON only: {{"queries": ["..."]}}'
            )
        parsed = await self._ask_json(
            instruction.format(n=self.spec.num_queries - 1), f"Question: {question}"
        )
        extra = parsed.get("queries", []) if isinstance(parsed, dict) else []
        queries = [question] + [q.strip() for q in extra if isinstance(q, str) and q.strip()]
        return {"queries": list(dict.fromkeys(queries))[: self.spec.num_queries + 1]}

    async def retrieve_vector(self, state: PipelineState) -> dict[str, Any]:
        texts = list(state.get("queries") or [state["question"]])
        hyde = state.get("hyde_document")
        if hyde:
            texts = [hyde]
        rankings: list[list[Candidate]] = []
        for index, text in enumerate(texts):
            embedding = await self.deps.embed(text)
            source = "hyde" if hyde else ("vector" if index == 0 else f"vector:q{index + 1}")
            rankings.append(await self.deps.vector_search(embedding, self.spec.candidate_k, source))
        update: dict[str, Any] = {"vector_hits": rankings}
        if self.spec.mmr and not state.get("question_embedding"):
            update["question_embedding"] = await self.deps.embed(state["question"])
        return update

    async def retrieve_keyword(self, state: PipelineState) -> dict[str, Any]:
        rankings = []
        for index, text in enumerate(state.get("queries") or [state["question"]]):
            source = "keyword" if index == 0 else f"keyword:q{index + 1}"
            rankings.append(await self.deps.keyword_search(text, self.spec.candidate_k, source))
        return {"keyword_hits": rankings}

    async def fuse_rrf(self, state: PipelineState) -> dict[str, Any]:
        rankings: list[list[Candidate]] = []
        if self.spec.retrieval is not RetrievalMode.KEYWORD:
            rankings.extend(state.get("vector_hits") or [])
        if self.spec.retrieval is not RetrievalMode.VECTOR:
            rankings.extend(state.get("keyword_hits") or [])
        rankings = [r for r in rankings if r]
        if len(rankings) == 1:
            return {"candidates": rankings[0]}
        return {"candidates": techniques.reciprocal_rank_fusion(rankings, k=self.spec.rrf_k)}

    async def mmr(self, state: PipelineState) -> dict[str, Any]:
        query_embedding = state.get("question_embedding") or await self.deps.embed(
            state["question"]
        )
        picked = techniques.maximal_marginal_relevance(
            query_embedding,
            state.get("candidates") or [],
            k=max(self.spec.top_k * 2, self.spec.top_k),
            lambda_mult=self.spec.mmr_lambda,
        )
        return {"candidates": picked, "question_embedding": query_embedding}

    async def rerank(self, state: PipelineState) -> dict[str, Any]:
        candidates = state.get("candidates") or []
        if self.spec.rerank is RerankMode.LLM and self.helpers_available and candidates:
            pool = candidates[:LLM_RERANK_LIMIT]
            listing = "\n".join(f"[{i}] {c.content[:500]}" for i, c in enumerate(pool))
            parsed = await self._ask_json(
                "Score how useful each passage is for answering the question, 0-10. "
                'Reply with JSON only: {"scores": [n, ...]} in passage order.',
                f"Question: {state['question']}\n\nPassages:\n{listing}",
            )
            scores = parsed.get("scores") if isinstance(parsed, dict) else None
            if isinstance(scores, list) and len(scores) == len(pool):
                numeric = [float(s) if isinstance(s, int | float) else 0.0 for s in scores]
                order = sorted(range(len(pool)), key=lambda i: (-numeric[i], i))
                ranked = [pool[i].with_score(numeric[i]) for i in order]
                return {"candidates": ranked + list(candidates[LLM_RERANK_LIMIT:])}
        return {"candidates": techniques.bm25_rerank(state["question"], candidates)}

    async def grade_documents(self, state: PipelineState) -> dict[str, Any]:
        pool = (state.get("candidates") or [])[: max(self.spec.top_k * 2, 6)]
        relevant: list[Candidate] = []
        if self.helpers_available and pool:
            listing = "\n".join(f"[{i}] {c.content[:400]}" for i, c in enumerate(pool))
            parsed = await self._ask_json(
                "Decide which passages contain information relevant to the question. "
                'Reply with JSON only: {"relevant": [indices]}',
                f"Question: {state['question']}\n\nPassages:\n{listing}",
            )
            indices = parsed.get("relevant") if isinstance(parsed, dict) else None
            if isinstance(indices, list):
                relevant = [pool[i] for i in indices if isinstance(i, int) and 0 <= i < len(pool)]
            else:
                relevant = list(pool)
        else:
            terms = set(techniques.tokenize(state["question"]))
            relevant = [c for c in pool if terms & set(techniques.tokenize(c.content))]
        return {"candidates": relevant, "relevant_count": len(relevant)}

    def route_after_grading(self, state: PipelineState) -> str:
        enough = state.get("relevant_count", 0) >= self.spec.min_relevant
        if enough or state.get("rewrites", 0) >= self.spec.max_rewrites:
            return "continue"
        return "rewrite"

    async def rewrite_query(self, state: PipelineState) -> dict[str, Any]:
        question = state["question"]
        if self.helpers_available:
            rewritten = (
                await self._ask(
                    "Rewrite the search query to improve recall in a document search. Use key "
                    "nouns and synonyms. Reply with the query only.",
                    question,
                    max_tokens=128,
                )
            ).strip() or question
        else:
            rewritten = " ".join(techniques.tokenize(question)) or question
        return {
            "queries": [rewritten],
            "hyde_document": None,
            "rewrites": state.get("rewrites", 0) + 1,
        }

    async def compress_context(self, state: PipelineState) -> dict[str, Any]:
        compressed = [
            replace(c, content=techniques.compress(c.content, state["question"]))
            for c in (state.get("candidates") or [])[: self.spec.top_k]
        ]
        return {"candidates": compressed}

    async def generate(self, state: PipelineState) -> dict[str, Any]:
        documents = (state.get("candidates") or [])[: self.spec.top_k]
        retrieval = RetrievalResult(
            query=state["question"],
            top_k=self.spec.top_k,
            score_threshold=self.spec.score_threshold,
            chunks=[
                RetrievedChunk(
                    chunk_id=uuid.UUID(c.chunk_id),
                    document_id=uuid.UUID(c.document_id),
                    knowledge_base_id=uuid.UUID(c.knowledge_base_id),
                    document_name=c.document_name,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    score=c.score,
                    metadata=c.metadata,
                )
                for c in documents
            ],
        )
        prompt = build_prompt(
            question=state["question"],
            retrieval=retrieval,
            system_prompt=self.spec.system_prompt,
            template=DEFAULT_TEMPLATE,
            no_answer_behavior=NoAnswerBehavior.REFUSE,
            no_answer_text=DEFAULT_NO_ANSWER_TEXT,
        )
        if prompt.no_context:
            return {
                "documents": [],
                "answer": DEFAULT_NO_ANSWER_TEXT,
                "citations": [],
                "finish_reason": "no_context",
                "model": self.deps.model,
            }
        response = await self.deps.llm.generate(
            LLMRequest(
                model=self.deps.model,
                system=prompt.system,
                messages=prompt.messages,
                sources=prompt.sources,
                max_tokens=self.spec.max_tokens,
            )
        )
        return {
            "documents": documents,
            "answer": response.text,
            "citations": extract_citations(response.text, prompt.sources),
            "finish_reason": response.finish_reason,
            "model": response.model,
        }

    async def self_check(self, state: PipelineState) -> dict[str, Any]:
        contexts = [c.content for c in state.get("documents") or []]
        answer = state.get("answer", "")
        score = techniques.lexical_groundedness(answer, contexts)
        if self.helpers_available and contexts:
            parsed = await self._ask_json(
                "Rate from 0 to 1 how fully the ANSWER is supported by the SOURCES. "
                'Reply with JSON only: {"score": 0.0}',
                "SOURCES:\n" + "\n---\n".join(x[:600] for x in contexts) + f"\n\nANSWER:\n{answer}",
            )
            value = parsed.get("score") if isinstance(parsed, dict) else None
            if isinstance(value, int | float):
                score = round(min(max(float(value), 0.0), 1.0), 3)
        return {"groundedness": score, "grounded": score >= GROUNDED_THRESHOLD}


def _summarize(node: str, update: dict[str, Any]) -> dict[str, Any]:
    """Small, JSON-safe description of what a node produced (for the live trace)."""
    summary: dict[str, Any] = {}
    for key in ("queries", "hyde_document", "rewrites", "relevant_count", "note"):
        if key in update:
            summary[key] = update[key]
    for key in ("vector_hits", "keyword_hits"):
        if key in update:
            summary[key] = [len(r) for r in update[key]]
            merged = [c for ranking in update[key] for c in ranking]
            summary["top"] = _preview(sorted(merged, key=lambda c: -c.score), 5)
    if "candidates" in update:
        summary["count"] = len(update["candidates"])
        summary["top"] = _preview(update["candidates"])
    if node == "generate":
        summary["answer_chars"] = len(update.get("answer", ""))
        summary["citations"] = len(update.get("citations", []))
    if "groundedness" in update:
        summary["groundedness"] = update["groundedness"]
        summary["grounded"] = update["grounded"]
    return summary


def _traced(
    name: str, fn: Callable[[PipelineState], Awaitable[dict[str, Any]]], deps: PipelineDeps
) -> Callable[[PipelineState], Awaitable[dict[str, Any]]]:
    async def run(state: PipelineState) -> dict[str, Any]:
        if deps.emit:
            await deps.emit({"type": "node_started", "node": name})
        started = time.perf_counter()
        try:
            update = await fn(state)
        except Exception as exc:
            if deps.emit:
                await deps.emit({"type": "node_failed", "node": name, "error": type(exc).__name__})
            raise
        summary = _summarize(name, update)
        update = {k: v for k, v in update.items() if k != "note"}
        if deps.emit:
            await deps.emit(
                {
                    "type": "node_finished",
                    "node": name,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    "summary": summary,
                }
            )
        return update

    return run


def stage_names(spec: PipelineSpec) -> list[str]:
    """The ordered main-line stages for a spec (rewrite loop excluded)."""
    names = ["analyze_query"]
    if spec.query_strategy is not QueryStrategy.NONE:
        names.append("expand_query")
    if spec.retrieval is not RetrievalMode.KEYWORD:
        names.append("retrieve_vector")
    if spec.retrieval is not RetrievalMode.VECTOR:
        names.append("retrieve_keyword")
    names.append("fuse_rrf")
    if spec.mmr:
        names.append("mmr")
    if spec.rerank is not RerankMode.NONE:
        names.append("rerank")
    if spec.grade_documents:
        names.append("grade_documents")
    if spec.compress_context:
        names.append("compress_context")
    names.append("generate")
    if spec.self_check:
        names.append("self_check")
    return names


def build_graph(spec: PipelineSpec, deps: PipelineDeps) -> Any:
    """Compile the LangGraph state graph for ``spec``."""
    pipeline = _Pipeline(spec, deps)
    graph: Any = StateGraph(PipelineState)  # LangGraph overloads are too strict for closures
    names = stage_names(spec)
    for name in names:
        graph.add_node(name, _traced(name, getattr(pipeline, name), deps))
    retrievers: list[str] = [n for n in ("retrieve_vector", "retrieve_keyword") if n in names]

    graph.add_edge(START, "analyze_query")
    before_retrieval = "analyze_query"
    if "expand_query" in names:
        graph.add_edge("analyze_query", "expand_query")
        before_retrieval = "expand_query"
    for retriever in retrievers:
        graph.add_edge(before_retrieval, retriever)
    if len(retrievers) > 1:
        graph.add_edge(retrievers, "fuse_rrf")  # join: waits for every retriever
    else:
        graph.add_edge(retrievers[0], "fuse_rrf")
    tail = names[names.index("fuse_rrf") :]
    for current, following in pairwise(tail):
        if current == "grade_documents":
            graph.add_node("rewrite_query", _traced("rewrite_query", pipeline.rewrite_query, deps))
            graph.add_conditional_edges(
                "grade_documents",
                pipeline.route_after_grading,
                {"continue": following, "rewrite": "rewrite_query"},
            )
            for retriever in retrievers:
                graph.add_edge("rewrite_query", retriever)
        else:
            graph.add_edge(current, following)
    graph.add_edge(tail[-1], END)
    return graph.compile()


def export_topology(spec: PipelineSpec) -> dict[str, Any]:
    """Nodes/edges of the compiled graph (from LangGraph itself) with UI metadata + layout."""
    compiled = build_graph(spec, _NULL_DEPS)
    drawable = compiled.get_graph()
    nodes = []
    for node_id in drawable.nodes:
        if node_id in ("__start__", "__end__"):
            info = StageInfo("Start" if node_id == "__start__" else "End", "", "")
        else:
            info = STAGES[node_id]
        nodes.append(
            {
                "id": node_id,
                "label": info.label,
                "technique": info.technique,
                "description": info.description,
                "kind": "terminal" if node_id.startswith("__") else "stage",
            }
        )
    edges = [
        {
            "source": edge.source,
            "target": edge.target,
            "conditional": bool(edge.conditional),
            "label": str(edge.data) if edge.data else None,
        }
        for edge in drawable.edges
    ]
    return {"nodes": nodes, "edges": edges, "layout": _layout(nodes, edges)}


def _layout(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Longest-path layering (back edges of the rewrite loop ignored) → column/row."""
    order = [n["id"] for n in nodes]
    forward = [e for e in edges if e["source"] != "rewrite_query"]
    depth = dict.fromkeys(order, 0)
    for _ in range(len(order)):
        for edge in forward:
            depth[edge["target"]] = max(depth[edge["target"]], depth[edge["source"]] + 1)
    rows: dict[int, int] = {}
    layout: dict[str, dict[str, int]] = {}
    for node_id in order:
        column = depth[node_id]
        if node_id == "rewrite_query":
            layout[node_id] = {"column": column, "row": 1}
            continue
        layout[node_id] = {"column": column, "row": rows.get(column, 0)}
        rows[column] = rows.get(column, 0) + 1
    return layout


class _NullLLM(LLMProvider):
    provider_id = "null"
    display_name = "Null"
    local_demo = True
    supports_temperature = False

    @property
    def models(self) -> list[str]:
        return ["null"]

    @property
    def default_model(self) -> str:
        return "null"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> Any:  # pragma: no cover - never run
        raise NotImplementedError


async def _no_embed(_text: str) -> list[float]:  # pragma: no cover - never run
    return []


async def _no_search(*_args: Any) -> list[Candidate]:  # pragma: no cover - never run
    return []


_NULL_DEPS = PipelineDeps(
    embed=_no_embed,
    vector_search=_no_search,
    keyword_search=_no_search,
    llm=_NullLLM(),
    model="null",
)


async def run_pipeline(spec: PipelineSpec, deps: PipelineDeps, question: str) -> PipelineState:
    """Run the compiled graph to completion and return the final state."""
    compiled = build_graph(spec, deps)
    recursion_limit = 10 + 4 * (len(stage_names(spec)) + spec.max_rewrites * 4)
    result: PipelineState = await compiled.ainvoke(
        {"question": question}, config={"recursion_limit": recursion_limit}
    )
    return result
