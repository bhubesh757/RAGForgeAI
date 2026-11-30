"""Monitoring API schemas (see docs/v0.4-plan.md, Contract M)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import ConfigDict, Field

from app.api.schemas import ApiModel
from app.db.models import RunSource, RunStatus


class Window(StrEnum):
    """Supported look-back windows."""

    H24 = "24h"
    D7 = "7d"
    D30 = "30d"


class Totals(ApiModel):
    """Whole-window run totals. ``error_rate`` is failed / (succeeded + failed)."""

    runs: int
    succeeded: int
    failed: int
    cancelled: int
    running: int
    error_rate: float
    p50_ms: float | None
    p95_ms: float | None
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float | None


class Bucket(ApiModel):
    """One time bucket (zero-filled when empty)."""

    bucket_start: datetime
    runs: int
    failed: int
    p50_ms: float | None
    p95_ms: float | None
    total_tokens: int
    cost_usd: float | None


class SourceStat(ApiModel):
    """Runs per source."""

    source: RunSource
    runs: int
    failed: int
    p95_ms: float | None


class FlowStat(ApiModel):
    """Runs per flow."""

    flow_id: uuid.UUID
    flow_name: str
    runs: int
    failed: int
    p95_ms: float | None
    total_tokens: int


class DeploymentStat(ApiModel):
    """Invocations per deployment."""

    deployment_id: uuid.UUID
    name: str
    slug: str
    invocations: int
    failed: int
    p95_ms: float | None
    last_invoked_at: datetime | None


class NodeTypeStat(ApiModel):
    """Node executions per node type."""

    node_type: str
    executions: int
    failed: int
    p95_ms: float | None


class ErrorStat(ApiModel):
    """A recurring failure code."""

    code: str
    message: str
    count: int
    last_seen: datetime
    sample_run_id: uuid.UUID


class Feedback(ApiModel):
    """Playground thumbs up/down on assistant answers."""

    up: int
    down: int
    rated: int
    total_answers: int


class MonitoringSummary(ApiModel):
    """Aggregated run metrics for a project window."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    window: Window
    from_: datetime = Field(alias="from")
    to: datetime
    bucket: Literal["hour", "day"]
    totals: Totals
    timeseries: list[Bucket]
    by_source: list[SourceStat]
    by_flow: list[FlowStat]
    by_deployment: list[DeploymentStat]
    node_types: list[NodeTypeStat]
    top_errors: list[ErrorStat]
    feedback: Feedback


class RunError(ApiModel):
    """Sanitized run error."""

    code: str
    message: str


class FailureItem(ApiModel):
    """A recent failed run."""

    run_id: uuid.UUID
    source: RunSource
    flow_id: uuid.UUID | None
    flow_name: str | None
    deployment_id: uuid.UUID | None
    status: RunStatus
    error: RunError | None
    created_at: datetime
    duration_ms: float | None


class FailureList(ApiModel):
    """Recent failures, newest first."""

    items: list[FailureItem]
