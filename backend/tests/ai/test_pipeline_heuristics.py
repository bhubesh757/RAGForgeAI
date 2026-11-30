"""Demo-mode keyword heuristics for pipeline generation (no model, no database)."""

from types import SimpleNamespace

import pytest

from app.ai.code_generator import compiles, generate_pipeline_code
from app.ai.llm import AiModel
from app.ai.pipeline_generator import heuristic_spec
from app.pipelines.spec import PipelineSpec, RerankMode, RetrievalMode


@pytest.mark.parametrize(
    "prompt",
    [
        "Product manuals full of SKUs; answers must be well grounded.",
        "Our docs mention exact names and codes.",
        "Look up error codes in the runbook",
    ],
)
def test_exact_terms_switch_on_hybrid_retrieval(prompt: str) -> None:
    spec, techniques = heuristic_spec(prompt)
    assert spec.retrieval == RetrievalMode.HYBRID
    assert "hybrid search + RRF" in techniques


@pytest.mark.parametrize(
    "prompt",
    [
        "If the retrieved chunks are weak, rewrite the query and search again.",
        "Use corrective RAG",
    ],
)
def test_rewrite_language_switches_on_grading_loop(prompt: str) -> None:
    spec, techniques = heuristic_spec(prompt)
    assert spec.grade_documents is True
    assert "document grading + rewrite loop" in techniques


def test_live_demo_prompt_maps_to_hybrid_grading_and_self_check() -> None:
    spec, _ = heuristic_spec(
        "Our docs mention exact names and codes. Answers must be well grounded; if the "
        "retrieved chunks are weak, rewrite the query and search again."
    )
    assert spec.retrieval == RetrievalMode.HYBRID
    assert spec.rerank == RerankMode.BM25
    assert spec.grade_documents is True
    assert spec.self_check is True


def test_explicit_llm_rerank_wins_over_hybrid_default() -> None:
    spec, _ = heuristic_spec("hybrid search with LLM rerank")
    assert spec.rerank == RerankMode.LLM


def test_plain_prompt_keeps_defaults() -> None:
    spec, techniques = heuristic_spec("Answer questions about our handbook")
    assert techniques == []
    assert spec.retrieval == RetrievalMode.VECTOR


async def test_demo_code_generation_applies_requested_techniques() -> None:
    ai = AiModel(provider=SimpleNamespace(local_demo=True), model="demo")  # type: ignore[arg-type]
    base = PipelineSpec(retrieval=RetrievalMode.HYBRID)
    draft = await generate_pipeline_code(
        ai, "Hybrid search with BM25 reranking and a groundedness check", base
    )
    assert compiles(draft.code)
    assert '"bm25_rerank"' in draft.code or "bm25_rerank(" in draft.code
    assert "self_check" in draft.code
    assert "BM25 rerank" in draft.explanation
    assert "groundedness self-check" in draft.explanation
