"""Run, node-run and run-event API schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.api.schemas import ApiModel
from app.db.models import NodeRunStatus, RunSource, RunStatus
from app.runtime.events import RunEvent


class RunMetrics(BaseModel):
    """Aggregated run metrics; ``None`` means unknown (never fabricated)."""

    duration_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cost_usd: float | None = None


class RunError(BaseModel):
    """Sanitized run-level error."""

    code: str
    message: str


class RunSummary(ApiModel):
    """A run without its graph snapshot (used in lists)."""

    id: uuid.UUID
    project_id: uuid.UUID
    flow_id: uuid.UUID | None
    flow_version: int | None
    source: RunSource
    status: RunStatus
    inputs: dict[str, Any]
    outputs: dict[str, Any] | None
    error: RunError | None
    metrics: RunMetrics
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class RunOut(RunSummary):
    """A run including the immutable graph snapshot it executes."""

    graph_snapshot: dict[str, Any]


class NodeRunLog(BaseModel):
    """One node log line."""

    ts: datetime
    level: str
    message: str


class NodeRunOut(ApiModel):
    """Trace of one node within a run (inputs/outputs are redacted)."""

    node_id: str
    node_type: str
    status: NodeRunStatus
    inputs: dict[str, Any] | None
    outputs: dict[str, Any] | None
    error: RunError | None
    metrics: dict[str, Any]
    logs: list[NodeRunLog]
    attempts: int
    duration_ms: float | None
    started_at: datetime | None
    finished_at: datetime | None


class RunDetail(RunOut):
    """A run with its per-node traces."""

    node_runs: list[NodeRunOut]


class RunSummaryList(BaseModel):
    """List wrapper for run summaries."""

    items: list[RunSummary]


class RunEventList(BaseModel):
    """List wrapper for run events."""

    items: list[RunEvent]
