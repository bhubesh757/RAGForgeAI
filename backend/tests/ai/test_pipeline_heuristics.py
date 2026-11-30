"""Demo-mode keyword heuristics for pipeline generation (no model, no database)."""

import pytest

from app.ai.pipeline_generator import heuristic_spec
from app.pipelines.spec import RetrievalMode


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
    assert spec.grade_documents is True
    assert spec.self_check is True


def test_plain_prompt_keeps_defaults() -> None:
    spec, techniques = heuristic_spec("Answer questions about our handbook")
    assert techniques == []
    assert spec.retrieval == RetrievalMode.VECTOR
