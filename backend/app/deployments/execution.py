"""Synchronous run execution in the API process (deployments and the MCP ``ask`` tool).

The run is created through the normal path (``app.runtime.runs.create_run``) so it is
validated, traced and listed in Runs like any other run. The background job that
``create_run`` enqueues is removed in the same transaction and the run is executed
in-process instead, so a worker can never pick the same run up concurrently.
"""

import asyncio
import json
import uuid
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.db.base import utcnow
from app.db.models import Job, NodeRun, NodeRunStatus, Run, RunSource, RunStatus
from app.flows.schema import FlowGraph
from app.jobs.contract import JobKind
from app.nodes.core.input import INPUT_NODE_TYPE
from app.observability.logging import get_logger
from app.runtime.events import EventError
from app.runtime.executor import execute_run
from app.runtime.lifecycle import TERMINAL_RUN_STATUSES, finish_run
from app.runtime.recorder import RunEventRecorder
from app.runtime.runs import create_run

_logger = get_logger(__name__)

INVOKE_TIMEOUT_CODE = "invoke_timeout"
_TIMEOUT_ERROR = EventError(
    code=INVOKE_TIMEOUT_CODE, message="The synchronous invocation exceeded its time limit"
)


@dataclass(frozen=True)
class SyncRunResult:
    """Outcome of a synchronously executed run."""

    run: Run
    timed_out: bool


def normalize_inputs(
    graph: FlowGraph, raw_inputs: dict[str, Any], settings: Settings
) -> dict[str, str]:
    """Map caller inputs onto Input node ids.

    Keys may be Input node ids or Input node ``name``s; non-string values are JSON-encoded.
    """
    names: dict[str, str] = {}
    node_ids: set[str] = set()
    for node in graph.nodes:
        if node.type != INPUT_NODE_TYPE:
            continue
        node_ids.add(node.id)
        name = node.config.get("name")
        if isinstance(name, str):
            names.setdefault(name, node.id)
    inputs: dict[str, str] = {}
    for key, value in raw_inputs.items():
        target = key if key in node_ids else names.get(key, key)
        text = value if isinstance(value, str) else json.dumps(value)
        if len(text) > settings.deployment_max_input_chars:
            raise ValidationFailedError(
                f"Input '{key}' exceeds {settings.deployment_max_input_chars} characters",
                details={"field": f"inputs.{key}"},
            )
        inputs[target] = text
    return inputs


async def create_sync_run(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    graph: FlowGraph,
    inputs: dict[str, str],
    source: RunSource,
    flow_id: uuid.UUID | None,
    flow_version: int | None,
    settings: Settings,
) -> Run:
    """Create a validated queued run without a worker job (caller commits)."""
    run = await create_run(
        session,
        project_id=project_id,
        graph=graph,
        inputs=inputs,
        source=source,
        flow_id=flow_id,
        flow_version=flow_version,
        user_id=None,
        settings=settings,
    )
    await session.execute(
        delete(Job).where(
            Job.kind == JobKind.EXECUTE_RUN.value,
            Job.payload["run_id"].astext == str(run.id),
        )
    )
    return run


async def _abandon(run_id: uuid.UUID, session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Close a run whose execution task had to be cancelled (no worker will resume it)."""
    async with session_factory() as session, session.begin():
        run = await session.scalar(select(Run).where(Run.id == run_id).with_for_update())
        if run is None or run.status in TERMINAL_RUN_STATUSES:
            return
        open_nodes = await session.scalars(
            select(NodeRun).where(
                NodeRun.run_id == run_id,
                NodeRun.status.in_([NodeRunStatus.PENDING, NodeRunStatus.RUNNING]),
            )
        )
        for node_run in open_nodes:
            node_run.status = NodeRunStatus.CANCELLED
            node_run.finished_at = utcnow()
        recorder = await RunEventRecorder.for_run(session, run_id)
        await finish_run(session, run, recorder, status=RunStatus.CANCELLED, error=_TIMEOUT_ERROR)


async def execute_sync_run(
    run_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    timeout_seconds: float,
) -> SyncRunResult:
    """Execute a committed queued run, waiting at most ``timeout_seconds``.

    On timeout cooperative cancellation is requested and given
    ``deployment_cancel_grace_seconds`` to finish before the task is cancelled.
    """
    task = asyncio.create_task(execute_run(run_id, session_factory, settings))
    timed_out = False
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=timeout_seconds)
    except TimeoutError:
        timed_out = True
        async with session_factory() as session, session.begin():
            await session.execute(update(Run).where(Run.id == run_id).values(cancel_requested=True))
        try:
            await asyncio.wait_for(asyncio.shield(task), settings.deployment_cancel_grace_seconds)
        except TimeoutError:
            _logger.warning("sync_run_cancel_grace_exceeded", run_id=str(run_id))
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await _abandon(run_id, session_factory)
    async with session_factory() as session:
        run = await session.scalar(select(Run).where(Run.id == run_id))
    assert run is not None  # noqa: S101  (created and committed by the caller)
    return SyncRunResult(run=run, timed_out=timed_out)
