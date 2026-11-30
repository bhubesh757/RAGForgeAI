"""Monitoring aggregation: totals, percentiles, buckets, filters, errors, feedback, isolation."""

import itertools
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Deployment,
    Flow,
    NodeRun,
    PlaygroundMessage,
    PlaygroundSession,
    Run,
    RunSource,
    User,
)
from app.monitoring import service
from app.monitoring.schemas import Window
from tests.api.helpers import API, create_project, linear_graph_json
from tests.api_keys.helpers import bearer, create_api_key, create_deployment, create_versioned_flow
from tests.conftest import RegisterUser

pytestmark = pytest.mark.integration

NOW = datetime(2026, 6, 15, 12, 30, tzinfo=UTC)


async def _flow(client: httpx.AsyncClient, headers: dict[str, str], pid: str) -> str:
    flow_id, _ = await create_versioned_flow(client, headers, pid)
    return flow_id


def _run(
    pid: str,
    *,
    at: datetime,
    status: str = "succeeded",
    source: RunSource = RunSource.FLOW,
    flow_id: str | None = None,
    deployment_id: str | None = None,
    latency_ms: float | None = 100,
    metrics: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> Run:
    started = at
    finished = at + timedelta(milliseconds=latency_ms) if latency_ms is not None else None
    return Run(
        project_id=uuid.UUID(pid),
        flow_id=uuid.UUID(flow_id) if flow_id else None,
        deployment_id=uuid.UUID(deployment_id) if deployment_id else None,
        source=source,
        status=status,
        graph_snapshot={},
        inputs={},
        metrics=metrics or {},
        error=error,
        created_at=at,
        started_at=started,
        finished_at=finished,
    )


async def _user(db: AsyncSession) -> User:
    return (await db.scalars(select(User))).one()


async def test_totals_percentiles_tokens_and_cost(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    at = NOW - timedelta(hours=2)
    db_session.add_all(
        [
            _run(
                pid,
                at=at,
                latency_ms=100,
                metrics={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            ),
            _run(pid, at=at, latency_ms=200, metrics={"total_tokens": 20, "cost_usd": 0.5}),
            _run(pid, at=at, latency_ms=300, metrics={"cost_usd": 0.25}),
            _run(
                pid,
                at=at,
                status="failed",
                latency_ms=400,
                error={"code": "boom", "message": "x"},
            ),
            _run(pid, at=at, status="cancelled", latency_ms=None),
            _run(pid, at=at, status="running", latency_ms=None),
        ]
    )
    await db_session.commit()
    out = await service.get_summary(
        db_session, await _user(db_session), uuid.UUID(pid), window=Window.H24, now=NOW
    )
    t = out.totals
    assert (t.runs, t.succeeded, t.failed, t.cancelled, t.running) == (6, 3, 1, 1, 1)
    assert t.error_rate == pytest.approx(0.25)
    assert t.p50_ms == pytest.approx(250)  # latencies 100,200,300,400
    assert t.p95_ms == pytest.approx(385)
    assert (t.prompt_tokens, t.completion_tokens, t.total_tokens) == (10, 5, 35)
    assert t.cost_usd == pytest.approx(0.75)


async def test_cost_is_null_when_no_run_reports_it(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    db_session.add(_run(pid, at=NOW - timedelta(hours=1), metrics={"total_tokens": 7}))
    await db_session.commit()
    out = await service.get_summary(db_session, await _user(db_session), uuid.UUID(pid), now=NOW)
    assert out.totals.cost_usd is None
    assert out.totals.total_tokens == 7
    assert all(b.cost_usd is None for b in out.timeseries)


async def test_empty_project_is_zero_filled(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    response = await client.get(f"{API}/projects/{pid}/monitoring/summary", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["window"] == "24h"
    assert body["bucket"] == "hour"
    assert "from" in body
    assert len(body["timeseries"]) == 24
    assert body["totals"]["runs"] == 0
    assert body["totals"]["error_rate"] == 0
    assert body["totals"]["p50_ms"] is None
    assert body["totals"]["cost_usd"] is None
    assert body["feedback"] == {"up": 0, "down": 0, "rated": 0, "total_answers": 0}
    for window, n, bucket in (("7d", 7, "day"), ("30d", 30, "day")):
        r = await client.get(
            f"{API}/projects/{pid}/monitoring/summary?window={window}", headers=auth_headers
        )
        assert len(r.json()["timeseries"]) == n
        assert r.json()["bucket"] == bucket
    bad = await client.get(
        f"{API}/projects/{pid}/monitoring/summary?window=1y", headers=auth_headers
    )
    assert bad.status_code == 422


async def test_hourly_buckets_utc_zero_filled(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    db_session.add_all(
        [
            _run(pid, at=NOW.replace(minute=5), latency_ms=100),  # 12:00 bucket
            _run(pid, at=NOW.replace(minute=10), status="failed", latency_ms=300),
            _run(pid, at=NOW - timedelta(hours=3), latency_ms=50),  # 09:00 bucket
            _run(pid, at=NOW - timedelta(hours=30), latency_ms=50),  # outside the window
        ]
    )
    await db_session.commit()
    out = await service.get_summary(db_session, await _user(db_session), uuid.UUID(pid), now=NOW)
    assert out.from_ == datetime(2026, 6, 14, 13, 0, tzinfo=UTC)
    assert out.to == NOW
    assert len(out.timeseries) == 24
    starts = [b.bucket_start for b in out.timeseries]
    assert starts[0] == out.from_
    assert starts[-1] == datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    assert all(b - a == timedelta(hours=1) for a, b in itertools.pairwise(starts))
    by_start = {b.bucket_start: b for b in out.timeseries}
    last = by_start[datetime(2026, 6, 15, 12, 0, tzinfo=UTC)]
    assert (last.runs, last.failed) == (2, 1)
    assert last.p50_ms == pytest.approx(200)
    assert by_start[datetime(2026, 6, 15, 9, 0, tzinfo=UTC)].runs == 1
    assert sum(b.runs for b in out.timeseries) == 3 == out.totals.runs
    empty = by_start[datetime(2026, 6, 15, 10, 0, tzinfo=UTC)]
    assert (empty.runs, empty.failed, empty.total_tokens) == (0, 0, 0)
    assert empty.p50_ms is None


async def test_daily_buckets(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    db_session.add_all(
        [_run(pid, at=NOW - timedelta(days=d), metrics={"total_tokens": 10}) for d in (0, 0, 2, 6)]
        + [_run(pid, at=NOW - timedelta(days=8))]
    )
    await db_session.commit()
    out = await service.get_summary(
        db_session, await _user(db_session), uuid.UUID(pid), window=Window.D7, now=NOW
    )
    assert out.bucket == "day"
    assert [b.runs for b in out.timeseries] == [1, 0, 0, 0, 1, 0, 2]
    assert out.timeseries[0].bucket_start == datetime(2026, 6, 9, tzinfo=UTC)
    assert out.totals.runs == 4
    assert out.timeseries[-1].total_tokens == 20


async def test_filters_and_breakdowns(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    flow_a = await _flow(client, auth_headers, pid)
    flow_b = await _flow(client, auth_headers, pid)
    deployment = await create_deployment(client, auth_headers, pid, flow_a, slug="dep-one")
    at = NOW - timedelta(hours=1)
    db_session.add_all(
        [
            _run(pid, at=at, flow_id=flow_a, latency_ms=100),
            _run(pid, at=at, flow_id=flow_a, status="failed", latency_ms=100),
            _run(pid, at=at, flow_id=flow_b, source=RunSource.PLAYGROUND, latency_ms=100),
            _run(
                pid,
                at=at,
                flow_id=flow_a,
                source=RunSource.DEPLOYMENT,
                deployment_id=deployment["id"],
                latency_ms=400,
            ),
            _run(
                pid,
                at=at,
                flow_id=flow_a,
                source=RunSource.DEPLOYMENT,
                deployment_id=deployment["id"],
                status="failed",
                latency_ms=400,
            ),
            _run(pid, at=at, source=RunSource.EVALUATION, flow_id=flow_b),
        ]
    )
    await db_session.commit()
    user, project = await _user(db_session), uuid.UUID(pid)

    async def summary(**kw: Any) -> Any:
        return await service.get_summary(db_session, user, project, now=NOW, **kw)

    full = await summary()
    assert {s.source.value: (s.runs, s.failed) for s in full.by_source} == {
        "flow": (2, 1),
        "playground": (1, 0),
        "deployment": (2, 1),
        "evaluation": (1, 0),
    }
    assert {f.flow_id: f.runs for f in full.by_flow} == {
        uuid.UUID(flow_a): 4,
        uuid.UUID(flow_b): 2,
    }
    assert full.by_flow[0].flow_name == "Flow"
    (dep,) = full.by_deployment
    assert (dep.deployment_id, dep.name, dep.slug) == (
        uuid.UUID(deployment["id"]),
        deployment["name"],
        "dep-one",
    )
    assert (dep.invocations, dep.failed) == (2, 1)
    assert dep.p95_ms == pytest.approx(400)

    only_dep = await summary(source=RunSource.DEPLOYMENT)
    assert only_dep.totals.runs == 2
    assert [s.source.value for s in only_dep.by_source] == ["deployment"]
    by_dep = await summary(deployment_id=uuid.UUID(deployment["id"]))
    assert by_dep.totals.runs == 2
    by_flow = await summary(flow_id=uuid.UUID(flow_b))
    assert by_flow.totals.runs == 2
    assert {s.source.value for s in by_flow.by_source} == {"playground", "evaluation"}
    nothing = await summary(source=RunSource.FLOW, deployment_id=uuid.UUID(deployment["id"]))
    assert nothing.totals.runs == 0


async def test_node_types_and_top_errors(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    at = NOW - timedelta(hours=1)
    runs = [
        _run(pid, at=at - timedelta(minutes=i), status="failed", error=err)
        for i, err in enumerate(
            [
                {"code": "timeout", "message": "old timeout"},
                {"code": "timeout", "message": "latest timeout"},
                {"code": "timeout", "message": "newest?"},
                {"code": "bad_key", "message": "no key"},
                {"code": "bad_key", "message": "no key"},
                {"code": "rare", "message": "once"},
                {"code": "r2", "message": "m"},
                {"code": "r3", "message": "m"},
                {"code": "r4", "message": "m"},
            ]
        )
    ]
    ok = _run(pid, at=at)
    db_session.add_all([*runs, ok])
    await db_session.flush()
    db_session.add_all(
        [
            NodeRun(
                run_id=ok.id,
                node_id="a",
                node_type="rag.retriever",
                status="succeeded",
                duration_ms=100.0,
            ),
            NodeRun(
                run_id=runs[0].id,
                node_id="a",
                node_type="rag.retriever",
                status="failed",
                duration_ms=300.0,
            ),
            NodeRun(run_id=ok.id, node_id="b", node_type="core.output", status="succeeded"),
            NodeRun(run_id=ok.id, node_id="c", node_type="core.skip", status="skipped"),
        ]
    )
    await db_session.commit()
    out = await service.get_summary(db_session, await _user(db_session), uuid.UUID(pid), now=NOW)
    stats = {n.node_type: n for n in out.node_types}
    assert set(stats) == {"rag.retriever", "core.output"}
    assert (stats["rag.retriever"].executions, stats["rag.retriever"].failed) == (2, 1)
    assert stats["rag.retriever"].p95_ms == pytest.approx(290)
    assert stats["core.output"].p95_ms is None

    assert len(out.top_errors) == 5
    first = out.top_errors[0]
    assert (first.code, first.count) == ("timeout", 3)
    assert first.message == "old timeout"  # runs[0] is the most recent (smallest offset)
    assert first.sample_run_id == runs[0].id
    assert out.top_errors[1].code == "bad_key"
    assert out.top_errors[1].count == 2


async def test_feedback(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    flow = await _flow(client, auth_headers, pid)
    session = PlaygroundSession(project_id=uuid.UUID(pid), title="chat")
    db_session.add(session)
    await db_session.flush()
    at = NOW - timedelta(hours=1)

    def message(role: str, feedback: int | None, run: Run | None = None) -> PlaygroundMessage:
        return PlaygroundMessage(
            session_id=session.id,
            role=role,
            content="x",
            status="complete",
            feedback=feedback,
            run_id=run.id if run else None,
            created_at=at,
        )

    run_a = _run(pid, at=at, source=RunSource.PLAYGROUND, flow_id=flow)
    run_b = _run(pid, at=at, source=RunSource.PLAYGROUND)
    db_session.add_all([run_a, run_b])
    await db_session.flush()
    db_session.add_all(
        [
            message("user", None),
            message("assistant", 1, run_a),
            message("assistant", 1, run_b),
            message("assistant", -1, run_b),
            message("assistant", None, run_b),
        ]
    )
    await db_session.commit()
    user, project = await _user(db_session), uuid.UUID(pid)
    out = await service.get_summary(db_session, user, project, now=NOW)
    assert out.feedback.model_dump() == {"up": 2, "down": 1, "rated": 3, "total_answers": 4}
    scoped = await service.get_summary(db_session, user, project, now=NOW, flow_id=uuid.UUID(flow))
    assert scoped.feedback.model_dump() == {"up": 1, "down": 0, "rated": 1, "total_answers": 1}
    other = await service.get_summary(
        db_session, user, project, now=NOW, source=RunSource.DEPLOYMENT
    )
    assert other.feedback.total_answers == 0


async def test_failures_endpoint(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    flow = await _flow(client, auth_headers, pid)
    now = datetime.now(UTC)
    old = _run(pid, at=now - timedelta(hours=3), status="failed", flow_id=flow, latency_ms=50)
    old.error = {"code": "e1", "message": "first"}
    new = _run(pid, at=now - timedelta(hours=1), status="failed", latency_ms=70)
    new.error = {"code": "e2", "message": "second"}
    too_old = _run(pid, at=now - timedelta(days=3), status="failed")
    fine = _run(pid, at=now - timedelta(hours=1))
    db_session.add_all([old, new, too_old, fine])
    await db_session.commit()
    url = f"{API}/projects/{pid}/monitoring/failures"
    items = (await client.get(url, headers=auth_headers)).json()["items"]
    assert [i["run_id"] for i in items] == [str(new.id), str(old.id)]
    assert items[0]["error"] == {"code": "e2", "message": "second"}
    assert items[0]["flow_name"] is None
    assert items[1]["flow_name"] == "Flow"
    assert items[1]["source"] == "flow"
    assert items[1]["status"] == "failed"
    assert items[1]["duration_ms"] == pytest.approx(50)
    wide = (await client.get(f"{url}?window=7d&limit=1", headers=auth_headers)).json()["items"]
    assert [i["run_id"] for i in wide] == [str(new.id)]
    assert (await client.get(f"{url}?limit=0", headers=auth_headers)).status_code == 422


async def test_isolation_and_auth(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    register_user: RegisterUser,
    db_session: AsyncSession,
) -> None:
    pid = await create_project(client, auth_headers)
    other_pid = await create_project(client, auth_headers, name="Other")
    now = datetime.now(UTC)
    db_session.add_all(
        [_run(pid, at=now - timedelta(minutes=5)), _run(other_pid, at=now - timedelta(minutes=5))]
    )
    await db_session.commit()
    mine = await client.get(f"{API}/projects/{pid}/monitoring/summary", headers=auth_headers)
    assert mine.json()["totals"]["runs"] == 1

    bob = await register_user("bob@example.com")
    for path in ("summary", "failures"):
        url = f"{API}/projects/{pid}/monitoring/{path}"
        assert (await client.get(url, headers=bob)).status_code == 404
        assert (await client.get(url)).status_code == 401


async def test_deployment_invoke_records_source_and_deployment_id(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    flow_id, _ = await create_versioned_flow(
        client,
        auth_headers,
        pid,
        linear_graph_json(
            [{"id": "u", "type": "core.text_transform", "config": {"operation": "uppercase"}}]
        ),
    )
    _, token = await create_api_key(client, auth_headers, pid)
    deployment = await create_deployment(client, auth_headers, pid, flow_id, slug="mon-dep")
    invoke = await client.post(
        f"{API}/public/deployments/mon-dep/invoke",
        json={"inputs": {"q": "hi"}},
        headers=bearer(token),
    )
    assert invoke.status_code == 200, invoke.text
    run = await db_session.get(Run, uuid.UUID(invoke.json()["run_id"]))
    assert run is not None
    assert run.source == RunSource.DEPLOYMENT.value
    assert str(run.deployment_id) == deployment["id"]
    assert str(run.flow_id) == flow_id

    summary = (
        await client.get(
            f"{API}/projects/{pid}/monitoring/summary?source=deployment", headers=auth_headers
        )
    ).json()
    assert summary["totals"]["runs"] == 1
    assert summary["by_deployment"][0]["slug"] == "mon-dep"
    assert summary["by_deployment"][0]["last_invoked_at"] is not None

    # Deleting the deployment keeps the run (deployment_id is nulled).
    row = await db_session.get(Deployment, uuid.UUID(deployment["id"]))
    assert row is not None
    await db_session.delete(row)
    await db_session.commit()
    await db_session.refresh(run)
    assert run.deployment_id is None
    assert (await db_session.get(Flow, uuid.UUID(flow_id))) is not None
