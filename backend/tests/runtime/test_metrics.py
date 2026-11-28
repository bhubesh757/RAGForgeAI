"""Run metric aggregation never fabricates unknown values."""

from app.nodes.contract import NodeMetrics
from app.runtime.metrics import aggregate_run_metrics


def test_unknown_token_counts_stay_null() -> None:
    metrics = aggregate_run_metrics([NodeMetrics(), NodeMetrics()], 12.5)
    assert metrics.duration_ms == 12.5
    assert metrics.prompt_tokens is None
    assert metrics.total_tokens is None
    assert metrics.cost_usd is None


def test_known_counts_are_summed() -> None:
    metrics = aggregate_run_metrics(
        [
            NodeMetrics(prompt_tokens=3, completion_tokens=2, total_tokens=5),
            NodeMetrics(),
            NodeMetrics(prompt_tokens=1, total_tokens=1, cost_usd=0.5),
        ],
        1.0,
    )
    assert (metrics.prompt_tokens, metrics.completion_tokens, metrics.total_tokens) == (4, 2, 6)
    assert metrics.cost_usd == 0.5
