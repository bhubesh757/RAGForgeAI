"""Monitoring aggregation: SQL percentiles and zero-filled UTC time buckets over ``runs``."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RunSource, User
from app.monitoring.schemas import (
    Bucket,
    DeploymentStat,
    ErrorStat,
    FailureItem,
    FailureList,
    Feedback,
    FlowStat,
    MonitoringSummary,
    NodeTypeStat,
    RunError,
    SourceStat,
    Totals,
    Window,
)
from app.projects.access import get_accessible_project

# window -> (bucket unit, number of buckets); the last bucket contains ``now``.
_WINDOWS: dict[Window, tuple[str, int]] = {
    Window.H24: ("hour", 24),
    Window.D7: ("day", 7),
    Window.D30: ("day", 30),
}
_TOP_FLOWS = 10
_TOP_ERRORS = 5

# Per-run base set. Latency is only defined for finished runs; token/cost keys
# are NULL when the run did not report them (so cost stays NULL, never 0).
_BASE = """
WITH base AS (
  SELECT r.id, r.source, r.flow_id, r.deployment_id, r.status, r.error, r.created_at,
    CASE WHEN r.started_at IS NOT NULL AND r.finished_at IS NOT NULL
      THEN EXTRACT(EPOCH FROM (r.finished_at - r.started_at)) * 1000 END AS lat,
    COALESCE(
      (r.metrics ->> 'total_tokens')::float,
      (r.metrics ->> 'prompt_tokens')::float + (r.metrics ->> 'completion_tokens')::float
    ) AS tt,
    (r.metrics ->> 'prompt_tokens')::float AS pt,
    (r.metrics ->> 'completion_tokens')::float AS ct,
    (r.metrics ->> 'cost_usd')::float AS cost
  FROM runs r
  WHERE r.project_id = :pid AND r.created_at >= :from_ AND r.created_at <= :to_
    AND (CAST(:source AS text) IS NULL OR r.source = CAST(:source AS text))
    AND (CAST(:flow_id AS uuid) IS NULL OR r.flow_id = CAST(:flow_id AS uuid))
    AND (CAST(:deployment_id AS uuid) IS NULL OR r.deployment_id = CAST(:deployment_id AS uuid))
)
"""
_P50 = "percentile_cont(0.5) WITHIN GROUP (ORDER BY {col})"
_P95 = "percentile_cont(0.95) WITHIN GROUP (ORDER BY {col})"


def _pct(col: str, q: str) -> str:
    return (_P50 if q == "50" else _P95).format(col=col)


async def _rows(session: AsyncSession, sql: str, params: dict[str, Any]) -> list[Any]:
    return list((await session.execute(text(sql), params)).mappings().all())


def _int(value: Any) -> int:
    return int(value) if value is not None else 0


def _float(value: Any) -> float | None:
    return float(value) if value is not None else None


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _window_bounds(window: Window, now: datetime) -> tuple[str, int, datetime, datetime]:
    unit, count = _WINDOWS[window]
    now = _utc(now)
    step = timedelta(hours=1) if unit == "hour" else timedelta(days=1)
    current = now.replace(minute=0, second=0, microsecond=0)
    if unit == "day":
        current = current.replace(hour=0)
    return unit, count, current - step * (count - 1), now


async def get_summary(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    *,
    window: Window = Window.H24,
    source: RunSource | None = None,
    flow_id: uuid.UUID | None = None,
    deployment_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> MonitoringSummary:
    """Aggregate a project's runs over ``window`` (all boundaries in UTC)."""
    project = await get_accessible_project(session, project_id, user)
    unit, count, start, end = _window_bounds(window, now or datetime.now(UTC))
    params: dict[str, Any] = {
        "pid": project.id,
        "from_": start,
        "to_": end,
        "source": source.value if source else None,
        "flow_id": flow_id,
        "deployment_id": deployment_id,
    }

    totals_row = (
        await _rows(
            session,
            _BASE
            + f"""
SELECT count(*) AS runs,
  count(*) FILTER (WHERE status = 'succeeded') AS succeeded,
  count(*) FILTER (WHERE status = 'failed') AS failed,
  count(*) FILTER (WHERE status = 'cancelled') AS cancelled,
  count(*) FILTER (WHERE status IN ('queued', 'running')) AS running,
  {_pct("lat", "50")} AS p50, {_pct("lat", "95")} AS p95,
  sum(pt) AS pt, sum(ct) AS ct, sum(tt) AS tt, sum(cost) AS cost
FROM base""",  # noqa: S608  (static fragments only; values are bound)
            params,
        )
    )[0]
    succeeded, failed = _int(totals_row["succeeded"]), _int(totals_row["failed"])
    finished = succeeded + failed
    totals = Totals(
        runs=_int(totals_row["runs"]),
        succeeded=succeeded,
        failed=failed,
        cancelled=_int(totals_row["cancelled"]),
        running=_int(totals_row["running"]),
        error_rate=failed / finished if finished else 0.0,
        p50_ms=_float(totals_row["p50"]),
        p95_ms=_float(totals_row["p95"]),
        prompt_tokens=_int(totals_row["pt"]),
        completion_tokens=_int(totals_row["ct"]),
        total_tokens=_int(totals_row["tt"]),
        cost_usd=_float(totals_row["cost"]),
    )

    series_rows = await _rows(
        session,
        _BASE
        + f"""
SELECT gs.b AS bucket_start, count(base.id) AS runs,
  count(base.id) FILTER (WHERE base.status = 'failed') AS failed,
  {_pct("base.lat", "50")} AS p50, {_pct("base.lat", "95")} AS p95,
  sum(base.tt) AS tt, sum(base.cost) AS cost
FROM generate_series(
    CAST(:from_ AS timestamptz), CAST(:to_ AS timestamptz), CAST(:step AS interval)
  ) AS gs(b)
LEFT JOIN base ON date_trunc('{unit}', base.created_at AT TIME ZONE 'UTC')
  = date_trunc('{unit}', gs.b AT TIME ZONE 'UTC')
GROUP BY gs.b ORDER BY gs.b""",  # noqa: S608  (unit is a constant from _WINDOWS)
        {**params, "step": timedelta(hours=1) if unit == "hour" else timedelta(days=1)},
    )
    timeseries = [
        Bucket(
            bucket_start=_utc(row["bucket_start"]),
            runs=_int(row["runs"]),
            failed=_int(row["failed"]),
            p50_ms=_float(row["p50"]),
            p95_ms=_float(row["p95"]),
            total_tokens=_int(row["tt"]),
            cost_usd=_float(row["cost"]),
        )
        for row in series_rows[:count]
    ]

    by_source = [
        SourceStat(
            source=RunSource(row["source"]),
            runs=_int(row["runs"]),
            failed=_int(row["failed"]),
            p95_ms=_float(row["p95"]),
        )
        for row in await _rows(
            session,
            _BASE
            + f"""
SELECT source, count(*) AS runs, count(*) FILTER (WHERE status = 'failed') AS failed,
  {_pct("lat", "95")} AS p95
FROM base GROUP BY source ORDER BY runs DESC, source""",  # noqa: S608
            params,
        )
    ]

    by_flow = [
        FlowStat(
            flow_id=row["flow_id"],
            flow_name=row["name"],
            runs=_int(row["runs"]),
            failed=_int(row["failed"]),
            p95_ms=_float(row["p95"]),
            total_tokens=_int(row["tt"]),
        )
        for row in await _rows(
            session,
            _BASE
            + f"""
SELECT base.flow_id, f.name, count(*) AS runs,
  count(*) FILTER (WHERE base.status = 'failed') AS failed,
  {_pct("base.lat", "95")} AS p95, sum(base.tt) AS tt
FROM base JOIN flows f ON f.id = base.flow_id
GROUP BY base.flow_id, f.name ORDER BY runs DESC, f.name LIMIT {_TOP_FLOWS}""",  # noqa: S608
            params,
        )
    ]

    by_deployment = [
        DeploymentStat(
            deployment_id=row["deployment_id"],
            name=row["name"],
            slug=row["slug"],
            invocations=_int(row["invocations"]),
            failed=_int(row["failed"]),
            p95_ms=_float(row["p95"]),
            last_invoked_at=row["last_invoked_at"],
        )
        for row in await _rows(
            session,
            _BASE
            + f"""
SELECT base.deployment_id, d.name, d.slug, count(*) AS invocations,
  count(*) FILTER (WHERE base.status = 'failed') AS failed,
  {_pct("base.lat", "95")} AS p95, d.last_invoked_at
FROM base JOIN deployments d ON d.id = base.deployment_id
GROUP BY base.deployment_id, d.name, d.slug, d.last_invoked_at
ORDER BY invocations DESC, d.name""",  # noqa: S608
            params,
        )
    ]

    node_types = [
        NodeTypeStat(
            node_type=row["node_type"],
            executions=_int(row["executions"]),
            failed=_int(row["failed"]),
            p95_ms=_float(row["p95"]),
        )
        for row in await _rows(
            session,
            _BASE
            + f"""
SELECT n.node_type, count(*) AS executions,
  count(*) FILTER (WHERE n.status = 'failed') AS failed,
  {_pct("n.duration_ms", "95")} AS p95
FROM base JOIN node_runs n ON n.run_id = base.id
WHERE n.status IN ('succeeded', 'failed')
GROUP BY n.node_type ORDER BY executions DESC, n.node_type""",  # noqa: S608
            params,
        )
    ]

    top_errors = [
        ErrorStat(
            code=row["code"],
            message=row["message"] or "",
            count=_int(row["cnt"]),
            last_seen=row["last_seen"],
            sample_run_id=row["sample"],
        )
        for row in await _rows(
            session,
            _BASE
            + f"""
SELECT COALESCE(error ->> 'code', 'unknown') AS code,
  (array_agg(COALESCE(error ->> 'message', '') ORDER BY created_at DESC))[1] AS message,
  count(*) AS cnt, max(created_at) AS last_seen,
  (array_agg(id ORDER BY created_at DESC))[1] AS sample
FROM base WHERE status = 'failed'
GROUP BY 1 ORDER BY cnt DESC, last_seen DESC LIMIT {_TOP_ERRORS}""",  # noqa: S608
            params,
        )
    ]

    feedback = await _feedback(session, params, source, deployment_id)

    return MonitoringSummary(
        window=window,
        from_=start,
        to=end,
        bucket="hour" if unit == "hour" else "day",
        totals=totals,
        timeseries=timeseries,
        by_source=by_source,
        by_flow=by_flow,
        by_deployment=by_deployment,
        node_types=node_types,
        top_errors=top_errors,
        feedback=feedback,
    )


async def _feedback(
    session: AsyncSession,
    params: dict[str, Any],
    source: RunSource | None,
    deployment_id: uuid.UUID | None,
) -> Feedback:
    """Thumbs on playground answers; filters that exclude playground runs yield zeros."""
    if deployment_id is not None or (source is not None and source != RunSource.PLAYGROUND):
        return Feedback(up=0, down=0, rated=0, total_answers=0)
    row = (
        await _rows(
            session,
            """
SELECT count(*) AS total,
  count(*) FILTER (WHERE m.feedback > 0) AS up,
  count(*) FILTER (WHERE m.feedback < 0) AS down
FROM playground_messages m
JOIN playground_sessions s ON s.id = m.session_id
LEFT JOIN runs r ON r.id = m.run_id
WHERE s.project_id = :pid AND m.role = 'assistant'
  AND m.created_at >= :from_ AND m.created_at <= :to_
  AND (CAST(:flow_id AS uuid) IS NULL OR r.flow_id = CAST(:flow_id AS uuid))""",
            params,
        )
    )[0]
    up, down = _int(row["up"]), _int(row["down"])
    return Feedback(up=up, down=down, rated=up + down, total_answers=_int(row["total"]))


async def list_failures(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    *,
    window: Window = Window.H24,
    limit: int = 20,
    now: datetime | None = None,
) -> FailureList:
    """Most recent failed runs in the window."""
    project = await get_accessible_project(session, project_id, user)
    _, _, start, end = _window_bounds(window, now or datetime.now(UTC))
    rows = await _rows(
        session,
        """
SELECT r.id, r.source, r.flow_id, f.name AS flow_name, r.deployment_id, r.status, r.error,
  r.created_at,
  CASE WHEN r.started_at IS NOT NULL AND r.finished_at IS NOT NULL
    THEN EXTRACT(EPOCH FROM (r.finished_at - r.started_at)) * 1000 END AS duration_ms
FROM runs r LEFT JOIN flows f ON f.id = r.flow_id
WHERE r.project_id = :pid AND r.status = 'failed'
  AND r.created_at >= :from_ AND r.created_at <= :to_
ORDER BY r.created_at DESC, r.id LIMIT :limit""",
        {"pid": project.id, "from_": start, "to_": end, "limit": limit},
    )
    items = []
    for row in rows:
        error = row["error"]
        items.append(
            FailureItem(
                run_id=row["id"],
                source=RunSource(row["source"]),
                flow_id=row["flow_id"],
                flow_name=row["flow_name"],
                deployment_id=row["deployment_id"],
                status=row["status"],
                error=(
                    RunError(
                        code=str(error.get("code", "unknown")),
                        message=str(error.get("message", "")),
                    )
                    if isinstance(error, dict)
                    else None
                ),
                created_at=row["created_at"],
                duration_ms=_float(row["duration_ms"]),
            )
        )
    return FailureList(items=items)
