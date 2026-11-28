"""Aggregation of node metrics into run metrics (unknown values stay ``None``)."""

from collections.abc import Sequence

from app.nodes.contract import NodeMetrics
from app.runtime.events import EventMetrics


def _sum_known[T: (int, float)](values: Sequence[T | None]) -> T | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def aggregate_run_metrics(node_metrics: Sequence[NodeMetrics], duration_ms: float) -> EventMetrics:
    """Sum token counts/cost only over nodes that reported them."""
    return EventMetrics(
        duration_ms=duration_ms,
        prompt_tokens=_sum_known([m.prompt_tokens for m in node_metrics]),
        completion_tokens=_sum_known([m.completion_tokens for m in node_metrics]),
        total_tokens=_sum_known([m.total_tokens for m in node_metrics]),
        cost_usd=_sum_known([m.cost_usd for m in node_metrics]),
    )


def node_event_metrics(metrics: NodeMetrics, duration_ms: float) -> EventMetrics:
    """Event metrics for one node."""
    return EventMetrics(
        duration_ms=duration_ms,
        prompt_tokens=metrics.prompt_tokens,
        completion_tokens=metrics.completion_tokens,
        total_tokens=metrics.total_tokens,
        cost_usd=metrics.cost_usd,
    )
