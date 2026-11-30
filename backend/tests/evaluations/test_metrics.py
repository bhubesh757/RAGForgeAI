"""Unit tests for the v1 evaluation metrics (pure functions)."""

import pytest

from app.evaluations import metrics as m
from app.evaluations.metrics import Retrieved


def chunks(*names: str) -> list[Retrieved]:
    return [
        Retrieved(filename=name, chunk_index=i, score=1.0 - i / 10) for i, name in enumerate(names)
    ]


def values(result: dict[str, dict[str, object]]) -> dict[str, object]:
    return {name: item["value"] for name, item in result.items()}


# ----------------------------------------------------------------------------- retrieval
def test_retrieval_metrics_absent_without_expected_sources() -> None:
    assert m.retrieval_metrics(chunks("a.txt"), [], 5) == {}
    assert m.retrieval_metrics(chunks("a.txt"), ["  ", ""], 5) == {}


def test_retrieval_metrics_hit_at_rank_two() -> None:
    result = m.retrieval_metrics(chunks("x.txt", "Policies.TXT", "y.txt"), ["policies.txt"], 5)
    assert values(result) == {
        m.HIT_RATE: 1.0,
        m.PRECISION: pytest.approx(1 / 3, abs=1e-4),
        m.RECALL: 1.0,
        m.MRR: 0.5,
    }
    assert all(item["error"] is None for item in result.values())


def test_retrieval_metrics_miss_is_zero_not_error() -> None:
    result = m.retrieval_metrics(chunks("x.txt", "y.txt"), ["policies.txt"], 5)
    assert values(result) == {m.HIT_RATE: 0.0, m.PRECISION: 0.0, m.RECALL: 0.0, m.MRR: 0.0}


def test_retrieval_metrics_nothing_retrieved() -> None:
    result = m.retrieval_metrics([], ["a.txt"], 5)
    assert values(result) == {m.HIT_RATE: 0.0, m.PRECISION: 0.0, m.RECALL: 0.0, m.MRR: 0.0}


def test_retrieval_metrics_duplicate_filenames_are_deduplicated() -> None:
    # Three chunks of the same relevant file + one other: precision over unique files.
    retrieved = chunks("a.txt", "A.txt", "a.txt", "b.txt")
    result = m.retrieval_metrics(retrieved, ["a.txt", "A.TXT", "c.txt"], 5)
    assert values(result) == {
        m.HIT_RATE: 1.0,
        m.PRECISION: 0.5,  # {a, b} retrieved, a relevant
        m.RECALL: 0.5,  # {a, c} expected (duplicate a dropped), a found
        m.MRR: 1.0,
    }


def test_retrieval_metrics_respect_k_and_paths() -> None:
    retrieved = chunks("x.txt", "y.txt", "docs/Target.md")
    assert values(m.retrieval_metrics(retrieved, ["target.md"], 2))[m.HIT_RATE] == 0.0
    at_three = values(m.retrieval_metrics(retrieved, ["target.md"], 3))
    assert at_three[m.HIT_RATE] == 1.0
    assert at_three[m.MRR] == pytest.approx(1 / 3, abs=1e-4)


def test_retrieval_metrics_invalid_k_is_an_error() -> None:
    result = m.retrieval_metrics(chunks("a.txt"), ["a.txt"], 0)
    assert all(item == {"value": None, "error": "k must be at least 1"} for item in result.values())


# -------------------------------------------------------------------------------- answer
def test_normalize_answer() -> None:
    assert m.normalize_answer("The  Answer, is: 30 days!") == "answer is 30 days"
    assert m.normalize_answer("“An” apple…") == "apple"


def test_answer_metrics_absent_without_expected_answer() -> None:
    assert m.answer_metrics("anything", None) == {}
    assert m.answer_metrics("anything", "   ") == {}


def test_answer_metrics_exact_and_contains() -> None:
    exact = values(m.answer_metrics("The refund window is 30 days.", "refund window is 30 days"))
    assert exact == {m.EXACT_MATCH: 1.0, m.CONTAINS_ANSWER: 1.0, m.TOKEN_F1: 1.0}
    partial = values(
        m.answer_metrics("You can get a refund within 30 days of purchase.", "30 days")
    )
    assert partial[m.EXACT_MATCH] == 0.0
    assert partial[m.CONTAINS_ANSWER] == 1.0
    assert 0.0 < float(partial[m.TOKEN_F1]) < 1.0  # type: ignore[arg-type]


def test_contains_answer_matches_whole_words_only() -> None:
    assert values(m.answer_metrics("It costs 300 rupees", "30"))[m.CONTAINS_ANSWER] == 0.0


def test_answer_metrics_empty_answer_scores_zero() -> None:
    result = values(m.answer_metrics("", "30 days"))
    assert result == {m.EXACT_MATCH: 0.0, m.CONTAINS_ANSWER: 0.0, m.TOKEN_F1: 0.0}


def test_answer_metrics_expected_only_punctuation_is_an_error() -> None:
    result = m.answer_metrics("anything", "?!")
    assert set(result) == {m.EXACT_MATCH, m.CONTAINS_ANSWER, m.TOKEN_F1}
    assert all(item["value"] is None and item["error"] for item in result.values())


def test_token_f1() -> None:
    assert m.token_f1("a b c", "a b c") == 1.0
    assert m.token_f1("refund policy", "shipping time") == 0.0
    assert m.token_f1("thirty days refund", "refund thirty days") == 1.0
    assert m.token_f1("refund days", "refund within thirty days") == pytest.approx(2 / 3)
    assert m.token_f1("", "x") == 0.0


# --------------------------------------------------------------------------- groundedness
def test_groundedness() -> None:
    contexts = ["Refunds are available within 30 days of purchase."]
    supported = m.groundedness_metric("Refunds are available within 30 days [1].", contexts)
    assert supported[m.GROUNDEDNESS]["value"] == 1.0
    unsupported = m.groundedness_metric("Shipping takes two weeks via courier.", contexts)
    assert unsupported[m.GROUNDEDNESS]["value"] == 0.0


def test_groundedness_absent_without_answer_or_context() -> None:
    assert m.groundedness_metric("", ["context"]) == {}
    assert m.groundedness_metric("   ", ["context"]) == {}
    assert m.groundedness_metric("answer", []) == {}
    assert m.groundedness_metric("answer", ["  "]) == {}


# ------------------------------------------------------------------------------- judge
@pytest.mark.parametrize(("raw", "expected"), [(1, 0.0), (3, 0.5), (5, 1.0), (4.0, 0.75)])
def test_judge_score(raw: float, expected: float) -> None:
    assert m.judge_score(raw) == expected


@pytest.mark.parametrize("raw", [0, 6, "5", None, True, float("nan")])
def test_judge_score_rejects_invalid(raw: object) -> None:
    with pytest.raises(ValueError, match="score"):
        m.judge_score(raw)


# ------------------------------------------------------------------------------- summary
def test_percentile() -> None:
    assert m.percentile([], 0.5) is None
    assert m.percentile([10.0], 0.95) == 10.0
    assert m.percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert m.percentile([float(i) for i in range(101)], 0.95) == 95.0


def test_summarize_counts_values_and_errors_separately() -> None:
    results = [
        {
            "status": "succeeded",
            "duration_ms": 100.0,
            "metrics": {"mrr": m.metric(1.0), "judge_relevance": m.metric_error("x")},
        },
        {"status": "succeeded", "duration_ms": 300.0, "metrics": {"mrr": m.metric(0.0)}},
        {"status": "failed", "duration_ms": 5.0, "metrics": {}},
    ]
    summary = m.summarize(results)
    assert summary["metrics"] == {
        "judge_relevance": {"mean": None, "count": 0, "errors": 1},
        "mrr": {"mean": 0.5, "count": 2, "errors": 0},
    }
    assert summary["cases_succeeded"] == 2
    assert summary["cases_failed"] == 1
    assert summary["latency_p50_ms"] == 200.0  # failed cases are excluded
    assert summary["latency_p95_ms"] == 290.0


def test_metric_clamps_and_errors() -> None:
    assert m.metric(1.5) == {"value": 1.0, "error": None}
    assert m.metric(-1) == {"value": 0.0, "error": None}
    assert m.metric_error("boom") == {"value": None, "error": "boom"}
