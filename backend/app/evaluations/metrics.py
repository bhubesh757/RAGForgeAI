"""Evaluation metrics (``evaluator_version`` v1). Pure functions, all values in [0, 1].

A metric is only computed when the case has the data for it; a metric that cannot be
evaluated is ``{"value": None, "error": "..."}`` — never a silent 0.
"""

import math
import re
import string
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from app.pipelines.techniques import lexical_groundedness

HIT_RATE = "hit_rate@k"
PRECISION = "precision@k"
RECALL = "recall@k"
MRR = "mrr"
EXACT_MATCH = "exact_match"
CONTAINS_ANSWER = "contains_answer"
TOKEN_F1 = "token_f1"  # noqa: S105  (metric name)
GROUNDEDNESS = "groundedness"
JUDGE_FAITHFULNESS = "judge_faithfulness"
JUDGE_RELEVANCE = "judge_relevance"

_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCTUATION = str.maketrans(
    "", "", string.punctuation + "\u201c\u201d\u2018\u2019\u00ab\u00bb\u2026\u2013\u2014"
)


@dataclass(frozen=True)
class Retrieved:
    """One retrieved chunk in rank order (``content`` feeds groundedness / the judge)."""

    filename: str
    chunk_index: int
    score: float
    content: str = ""


def metric(value: float) -> dict[str, Any]:
    """A successfully computed metric (clamped to [0, 1], rounded)."""
    return {"value": round(min(1.0, max(0.0, float(value))), 4), "error": None}


def metric_error(message: str) -> dict[str, Any]:
    """A metric whose evaluator failed."""
    return {"value": None, "error": message}


# ----------------------------------------------------------------------------- retrieval
def normalize_filename(name: str) -> str:
    """Case-insensitive filename key (path prefixes are ignored)."""
    cleaned = name.strip().replace("\\", "/").lower()
    return cleaned.rsplit("/", 1)[-1]


def _unique(names: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(names))


def retrieval_metrics(
    retrieved: Sequence[Retrieved], expected_sources: Sequence[str], k: int
) -> dict[str, dict[str, Any]]:
    """hit_rate@k, precision@k, recall@k and mrr over the first ``k`` retrieved chunks.

    Precision and recall de-duplicate by filename; MRR uses the chunk rank. Empty when the
    case has no expected sources.
    """
    expected = set(_unique(normalize_filename(s) for s in expected_sources if s.strip()))
    if not expected:
        return {}
    if k < 1:
        error = "k must be at least 1"
        return {name: metric_error(error) for name in (HIT_RATE, PRECISION, RECALL, MRR)}
    top = [normalize_filename(chunk.filename) for chunk in retrieved[:k]]
    unique_top = _unique(top)
    relevant = [name for name in unique_top if name in expected]
    first_rank = next((rank for rank, name in enumerate(top, start=1) if name in expected), None)
    return {
        HIT_RATE: metric(1.0 if relevant else 0.0),
        PRECISION: metric(len(relevant) / len(unique_top) if unique_top else 0.0),
        RECALL: metric(len(relevant) / len(expected)),
        MRR: metric(1.0 / first_rank if first_rank else 0.0),
    }


# -------------------------------------------------------------------------------- answer
def normalize_answer(text: str) -> str:
    """Lowercase, strip punctuation and articles, collapse whitespace (SQuAD-style)."""
    lowered = text.lower().translate(_PUNCTUATION)
    return " ".join(_ARTICLES.sub(" ", lowered).split())


def token_f1(answer: str, expected: str) -> float:
    """Token-overlap F1 between normalised answer and expected answer."""
    answer_tokens = normalize_answer(answer).split()
    expected_tokens = normalize_answer(expected).split()
    if not answer_tokens or not expected_tokens:
        return 1.0 if answer_tokens == expected_tokens else 0.0
    common = Counter(answer_tokens) & Counter(expected_tokens)
    overlap = sum(common.values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(answer_tokens)
    recall = overlap / len(expected_tokens)
    return 2 * precision * recall / (precision + recall)


def answer_metrics(answer: str, expected_answer: str | None) -> dict[str, dict[str, Any]]:
    """exact_match, contains_answer and token_f1; empty when there is no expected answer."""
    if expected_answer is None or not expected_answer.strip():
        return {}
    expected = normalize_answer(expected_answer)
    if not expected:
        error = "The expected answer is empty after normalisation"
        return {name: metric_error(error) for name in (EXACT_MATCH, CONTAINS_ANSWER, TOKEN_F1)}
    normalized = normalize_answer(answer)
    contained = bool(normalized) and re.search(rf"(^|\s){re.escape(expected)}($|\s)", normalized)
    return {
        EXACT_MATCH: metric(1.0 if normalized == expected else 0.0),
        CONTAINS_ANSWER: metric(1.0 if contained else 0.0),
        TOKEN_F1: metric(token_f1(answer, expected_answer)),
    }


def groundedness_metric(answer: str, contexts: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Lexical support of the answer by the retrieved context; empty without both."""
    texts = [c for c in contexts if c.strip()]
    if not answer.strip() or not texts:
        return {}
    return {GROUNDEDNESS: metric(lexical_groundedness(answer, texts))}


def judge_score(raw: Any) -> float:
    """Map a 1-5 judge score to [0, 1] (raises ValueError when out of range)."""
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise ValueError("score is not a number")
    score = float(raw)
    if math.isnan(score) or not 1.0 <= score <= 5.0:
        raise ValueError("score is not between 1 and 5")
    return (score - 1.0) / 4.0


# ------------------------------------------------------------------------------- summary
def percentile(values: Sequence[float], fraction: float) -> float | None:
    """Linear-interpolated percentile (like PostgreSQL ``percentile_cont``)."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    value = ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
    return round(value, 1)


def summarize(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """``EvalSummary`` from result dicts (``status``, ``metrics``, ``duration_ms``).

    ``mean`` is over successfully computed values, ``count`` is how many there are and
    ``errors`` how many evaluations of that metric failed.
    """
    values: dict[str, list[float]] = {}
    errors: dict[str, int] = {}
    latencies: list[float] = []
    succeeded = failed = 0
    for result in results:
        if result.get("status") == "succeeded":
            succeeded += 1
            if result.get("duration_ms") is not None:
                latencies.append(float(result["duration_ms"]))
        else:
            failed += 1
        for name, item in (result.get("metrics") or {}).items():
            values.setdefault(name, [])
            errors.setdefault(name, 0)
            if item.get("value") is None:
                errors[name] += 1
            else:
                values[name].append(float(item["value"]))
    return {
        "metrics": {
            name: {
                "mean": round(sum(vals) / len(vals), 4) if vals else None,
                "count": len(vals),
                "errors": errors[name],
            }
            for name, vals in sorted(values.items())
        },
        "cases_succeeded": succeeded,
        "cases_failed": failed,
        "latency_p50_ms": percentile(latencies, 0.5),
        "latency_p95_ms": percentile(latencies, 0.95),
    }
