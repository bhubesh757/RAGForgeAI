"""Runtime execution paths against a real database (fake/test nodes, no providers)."""

import asyncio
import uuid

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import NodeRunStatus, Run, RunStatus
from app.runtime.events import RunEventType
from app.runtime.executor import execute_run
from tests.runtime.fixtures import unit_registry
from tests.runtime.graphs import edge, graph, linear, node
from tests.runtime.support import fast_settings, load_run, make_project, queue_run

pytestmark = pytest.mark.integration

SessionFactory = async_sessionmaker[AsyncSession]


async def _run(
    session_factory: SessionFactory, settings: Settings, flow, inputs: dict[str, str], **overrides
) -> uuid.UUID:
    registry = unit_registry()
    project_id = await make_project(session_factory)
    run_id = await queue_run(session_factory, settings, registry, project_id, flow, inputs)
    await execute_run(run_id, session_factory, fast_settings(settings, **overrides), registry)
    return run_id


async def test_linear_success_with_ordered_events(
    session_factory: SessionFactory, settings: Settings
) -> None:
    flow = linear(("up", "core.text_transform", {"operation": "uppercase"}))
    run_id = await _run(session_factory, settings, flow, {"in": "hello"})
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.SUCCEEDED
    assert run.outputs == {"out": "HELLO"}
    assert run.error is None
    assert run.started_at is not None
    assert run.finished_at is not None
    assert run.metrics["duration_ms"] >= 0
    assert run.metrics["total_tokens"] is None
    assert {n: r.status for n, r in nodes.items()} == dict.fromkeys(
        ["in", "up", "out"], "succeeded"
    )
    assert nodes["up"].inputs == {"text": "hello"}
    assert nodes["up"].outputs == {"text": "HELLO"}
    assert nodes["up"].attempts == 1
    assert nodes["up"].duration_ms is not None
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))
    assert [(e.type, e.node_id) for e in events] == [
        (RunEventType.RUN_QUEUED, None),
        (RunEventType.RUN_STARTED, None),
        (RunEventType.NODE_STARTED, "in"),
        (RunEventType.NODE_SUCCEEDED, "in"),
        (RunEventType.NODE_STARTED, "up"),
        (RunEventType.NODE_SUCCEEDED, "up"),
        (RunEventType.NODE_STARTED, "out"),
        (RunEventType.NODE_SUCCEEDED, "out"),
        (RunEventType.RUN_SUCCEEDED, None),
    ]


async def test_failure_skips_downstream(
    session_factory: SessionFactory, settings: Settings
) -> None:
    flow = linear(("f", "test.fail", {"message": "bad input"}), ("t", "core.text_transform", {}))
    run_id = await _run(session_factory, settings, flow, {"in": "x"})
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert run.error == {"code": "validation_failed", "message": "Node 'f' failed: bad input"}
    assert nodes["f"].status == NodeRunStatus.FAILED
    assert nodes["f"].attempts == 1  # not retryable despite max_retries
    assert nodes["t"].status == nodes["out"].status == NodeRunStatus.SKIPPED
    assert events[-1].type == RunEventType.RUN_FAILED
    skipped = [e for e in events if e.type == RunEventType.NODE_SKIPPED]
    assert {e.node_id for e in skipped} == {"t", "out"}
    assert all(e.payload["reason"] == "run_failed" for e in skipped)


async def test_unexpected_errors_are_sanitized(
    session_factory: SessionFactory, settings: Settings
) -> None:
    run_id = await _run(session_factory, settings, linear(("c", "test.crash", {})), {"in": "x"})
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert nodes["c"].error == {"code": "node_error", "message": "The node failed unexpectedly"}
    everything = repr((run.error, [n.error for n in nodes.values()], [e.error for e in events]))
    assert "secret internal detail" not in everything


async def test_condition_branching(session_factory: SessionFactory, settings: Settings) -> None:
    flow = graph(
        [
            node("in", "core.input"),
            node("cond", "core.condition", operator="contains", value="yes"),
            node("up", "core.text_transform", operation="uppercase"),
            node("yes_out", "core.output"),
            node("no_out", "core.output"),
        ],
        [
            edge("in", "text", "cond", "text"),
            edge("cond", "true", "up", "text"),
            edge("up", "text", "yes_out", "value"),
            edge("cond", "false", "no_out", "value"),
        ],
    )
    run_id = await _run(session_factory, settings, flow, {"in": "yes please"})
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.SUCCEEDED
    assert run.outputs == {"yes_out": "YES PLEASE"}
    assert nodes["no_out"].status == NodeRunStatus.SKIPPED
    skip = next(e for e in events if e.type == RunEventType.NODE_SKIPPED)
    assert skip.payload == {"reason": "inactive_branch"}
    cond_done = next(
        e for e in events if e.type == RunEventType.NODE_SUCCEEDED and e.node_id == "cond"
    )
    assert cond_done.payload["active_ports"] == ["true"]

    run_id = await _run(session_factory, settings, flow, {"in": "nope"})
    run, nodes, _ = await load_run(session_factory, run_id)
    assert run.outputs == {"no_out": "nope"}
    assert nodes["up"].status == nodes["yes_out"].status == NodeRunStatus.SKIPPED


async def test_optional_input_from_inactive_branch_is_omitted(
    session_factory: SessionFactory, settings: Settings
) -> None:
    flow = graph(
        [
            node("in", "core.input"),
            node("cond", "core.condition", operator="equals", value="yes"),
            node("opt", "test.optional"),
            node("out", "core.output"),
        ],
        [
            edge("in", "text", "cond", "text"),
            edge("in", "text", "opt", "text"),
            edge("cond", "true", "opt", "extra"),
            edge("opt", "text", "out", "value"),
        ],
    )
    run_id = await _run(session_factory, settings, flow, {"in": "no"})
    run, _, _ = await load_run(session_factory, run_id)
    assert run.outputs == {"out": "no"}
    run_id = await _run(session_factory, settings, flow, {"in": "yes"})
    run, _, _ = await load_run(session_factory, run_id)
    assert run.outputs == {"out": "yesyes"}


async def test_node_definition_timeout(session_factory: SessionFactory, settings: Settings) -> None:
    run_id = await _run(
        session_factory, settings, linear(("s", "test.timed_sleep", {"seconds": 5})), {"in": "x"}
    )
    run, nodes, _ = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert nodes["s"].error is not None
    assert nodes["s"].error["code"] == "node_timeout"
    assert nodes["out"].status == NodeRunStatus.SKIPPED


async def test_default_node_timeout(session_factory: SessionFactory, settings: Settings) -> None:
    run_id = await _run(
        session_factory,
        settings,
        linear(("s", "test.sleep", {"seconds": 5})),
        {"in": "x"},
        node_default_timeout_seconds=0.2,
    )
    _, nodes, _ = await load_run(session_factory, run_id)
    assert nodes["s"].error is not None
    assert nodes["s"].error["code"] == "node_timeout"


async def test_whole_run_timeout(session_factory: SessionFactory, settings: Settings) -> None:
    run_id = await _run(
        session_factory,
        settings,
        linear(("s", "test.sleep", {"seconds": 5})),
        {"in": "x"},
        run_timeout_seconds=0.3,
    )
    run, nodes, _ = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert run.error is not None
    assert run.error["code"] == "run_timeout"
    assert nodes["out"].status == NodeRunStatus.SKIPPED


async def test_cancellation_of_running_node(
    session_factory: SessionFactory, settings: Settings
) -> None:
    registry = unit_registry()
    project_id = await make_project(session_factory)
    flow = linear(("s", "test.sleep", {"seconds": 30}))
    run_id = await queue_run(session_factory, settings, registry, project_id, flow, {"in": "x"})
    task = asyncio.create_task(
        execute_run(run_id, session_factory, fast_settings(settings), registry)
    )
    for _ in range(200):
        _, nodes, _ = await load_run(session_factory, run_id)
        if nodes and nodes["s"].status == NodeRunStatus.RUNNING:
            break
        await asyncio.sleep(0.02)
    async with session_factory() as session:
        await session.execute(update(Run).where(Run.id == run_id).values(cancel_requested=True))
        await session.commit()
    await asyncio.wait_for(task, timeout=5)
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.CANCELLED
    assert nodes["s"].status == NodeRunStatus.CANCELLED
    assert nodes["out"].status == NodeRunStatus.SKIPPED
    assert events[-1].type == RunEventType.RUN_CANCELLED
    assert any(e.type == RunEventType.NODE_CANCELLED for e in events)


async def test_cancel_requested_before_start(
    session_factory: SessionFactory, settings: Settings
) -> None:
    registry = unit_registry()
    project_id = await make_project(session_factory)
    run_id = await queue_run(session_factory, settings, registry, project_id, linear(), {"in": "x"})
    async with session_factory() as session:
        await session.execute(update(Run).where(Run.id == run_id).values(cancel_requested=True))
        await session.commit()
    await execute_run(run_id, session_factory, fast_settings(settings), registry)
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.CANCELLED
    assert nodes == {}
    assert [e.type for e in events] == [RunEventType.RUN_QUEUED, RunEventType.RUN_CANCELLED]


async def test_retries_retryable_provider_errors(
    session_factory: SessionFactory, settings: Settings
) -> None:
    run_id = await _run(
        session_factory, settings, linear(("f", "test.flaky", {"failures": 2})), {"in": "x"}
    )
    run, nodes, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.SUCCEEDED
    assert nodes["f"].attempts == 3
    assert [log["level"] for log in nodes["f"].logs] == ["warning", "warning"]
    assert sum(1 for e in events if e.type == RunEventType.NODE_LOG) == 2


async def test_retries_are_bounded(session_factory: SessionFactory, settings: Settings) -> None:
    run_id = await _run(
        session_factory, settings, linear(("f", "test.flaky", {"failures": 9})), {"in": "x"}
    )
    run, nodes, _ = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert nodes["f"].attempts == 3
    assert nodes["f"].error == {"code": "provider_error", "message": "upstream unavailable"}


async def test_traces_are_redacted_and_tokens_aggregated(
    session_factory: SessionFactory, settings: Settings
) -> None:
    flow = graph(
        [node("in", "core.input"), node("sec", "test.secret"), node("out", "core.output")],
        [edge("in", "text", "sec", "text"), edge("sec", "data", "out", "value")],
    )
    run_id = await _run(session_factory, settings, flow, {"in": "hi"})
    run, nodes, _ = await load_run(session_factory, run_id)
    assert run.status == RunStatus.SUCCEEDED
    expected = {
        "api_key": "***",
        "credential": "***",
        "nested": {"access_token": "***"},
        "max_tokens": 64,
        "visible": "hi",
    }
    assert nodes["sec"].outputs == {"data": expected}
    assert nodes["out"].inputs == {"value": expected}
    assert run.outputs == {"out": expected}
    assert (run.metrics["prompt_tokens"], run.metrics["total_tokens"]) == (10, 15)
    assert nodes["sec"].metrics["completion_tokens"] == 5


async def test_undeclared_output_port_fails_node(
    session_factory: SessionFactory, settings: Settings
) -> None:
    run_id = await _run(
        session_factory, settings, linear(("b", "test.bad_output", {})), {"in": "x"}
    )
    _, nodes, _ = await load_run(session_factory, run_id)
    assert nodes["b"].error is not None
    assert nodes["b"].error["code"] == "invalid_node_output"


async def test_interrupted_run_is_failed_and_execution_is_idempotent(
    session_factory: SessionFactory, settings: Settings
) -> None:
    registry = unit_registry()
    project_id = await make_project(session_factory)
    run_id = await queue_run(session_factory, settings, registry, project_id, linear(), {"in": "x"})
    async with session_factory() as session:
        await session.execute(update(Run).where(Run.id == run_id).values(status=RunStatus.RUNNING))
        await session.commit()
    await execute_run(run_id, session_factory, fast_settings(settings), registry)
    run, _, events = await load_run(session_factory, run_id)
    assert run.status == RunStatus.FAILED
    assert run.error is not None
    assert run.error["code"] == "run_interrupted"
    await execute_run(run_id, session_factory, fast_settings(settings), registry)
    _, _, events_after = await load_run(session_factory, run_id)
    assert len(events_after) == len(events)
