"""Execution event schema streamed to clients (SSE) and persisted in ``run_events``."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class RunEventType(StrEnum):
    """Event types emitted during a run, in causal order."""

    RUN_QUEUED = "run.queued"
    RUN_STARTED = "run.started"
    RUN_SUCCEEDED = "run.succeeded"
    RUN_FAILED = "run.failed"
    RUN_CANCELLED = "run.cancelled"
    NODE_STARTED = "node.started"
    NODE_SUCCEEDED = "node.succeeded"
    NODE_FAILED = "node.failed"
    NODE_SKIPPED = "node.skipped"
    NODE_CANCELLED = "node.cancelled"
    NODE_LOG = "node.log"


TERMINAL_RUN_EVENTS = frozenset(
    {RunEventType.RUN_SUCCEEDED, RunEventType.RUN_FAILED, RunEventType.RUN_CANCELLED}
)


class EventError(BaseModel):
    """Sanitized error details safe to show to users."""

    code: str
    message: str


class EventMetrics(BaseModel):
    """Metrics attached to an event; fields are ``None`` when unknown."""

    duration_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cost_usd: float | None = None


class RunEvent(BaseModel):
    """One ordered execution event. ``sequence`` is strictly increasing per run from 1."""

    run_id: uuid.UUID
    sequence: int
    timestamp: datetime
    type: RunEventType
    node_id: str | None = None
    status: str | None = None
    payload: dict[str, Any] = {}
    error: EventError | None = None
    metrics: EventMetrics | None = None
