"""Executes a queued run: compiles its graph snapshot and runs nodes in topological order.

Semantics (docs/contracts.md §4):

* per-node timeout (``definition.timeout_seconds`` or the default) bounded by the
  whole-run deadline (``settings.run_timeout_seconds``);
* retries (``definition.max_retries``) only for retryable provider errors;
* branch skipping: a node whose required input comes from an inactive output port
  (or from a skipped node) is skipped;
* failure: the failing node is ``failed``, every node not yet executed is ``skipped``
  and the run is ``failed``;
* cancellation: ``runs.cancel_requested`` is checked before each node and polled while
  a node runs; the running node task is cancelled cooperatively;
* every transition is persisted (``NodeRun`` + ``RunEvent``) and committed immediately
  so SSE clients see progress; traces are redacted with the union of every node's
  ``secret_config_fields`` (a secret must not leak into a downstream node's trace).
"""

import asyncio
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic_core import PydanticSerializationError, to_jsonable_python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, ProviderError
from app.db.base import utcnow
from app.db.models import NodeRun, NodeRunStatus, Run, RunStatus
from app.flows.schema import FlowGraph
from app.jobs.contract import PermanentJobError
from app.nodes.contract import LogEmitter, NodeExecutionContext, NodeMetrics, NodeResult
from app.nodes.core.input import RUN_INPUTS_VARIABLE
from app.nodes.core.output import OUTPUT_NODE_TYPE, OUTPUT_VALUE_PORT
from app.nodes.registry import NodeRegistry, get_node_registry
from app.observability.logging import get_logger
from app.observability.redaction import redact
from app.runtime.compiler import CompiledGraph, CompiledNode, GraphCompileError, compile_graph
from app.runtime.events import EventError, EventMetrics, RunEventType
from app.runtime.lifecycle import (
    CANCELLED_ERROR,
    TERMINAL_RUN_STATUSES,
    finish_run,
)
from app.runtime.metrics import aggregate_run_metrics, node_event_metrics
from app.runtime.recorder import RunEventRecorder

_logger = get_logger(__name__)

_INTERRUPTED_ERROR = EventError(
    code="run_interrupted", message="The worker stopped while this run was executing"
)
_RUN_TIMEOUT_ERROR = EventError(
    code="run_timeout", message="The run exceeded its maximum execution time"
)
_NODE_TIMEOUT_CODE = "node_timeout"
_UNEXPECTED_NODE_ERROR = EventError(code="node_error", message="The node failed unexpectedly")
_INVALID_OUTPUT_CODE = "invalid_node_output"


class SkipReason(StrEnum):
    """Why a node did not execute (``node.skipped`` payload)."""

    INACTIVE_BRANCH = "inactive_branch"
    RUN_FAILED = "run_failed"
    RUN_CANCELLED = "run_cancelled"


class _AttemptStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


@dataclass
class _Attempt:
    status: _AttemptStatus
    result: NodeResult | None = None
    error: BaseException | None = None


@dataclass
class _NodeState:
    status: NodeRunStatus
    outputs: dict[str, Any] = field(default_factory=dict)


@dataclass
class _NodeOutcome:
    status: NodeRunStatus
    error: EventError | None = None
    run_timed_out: bool = False


def normalize_error(exc: BaseException, *, run_id: uuid.UUID, node_id: str) -> EventError:
    """Map an exception to a client-safe error; unexpected errors are logged, not exposed."""
    if isinstance(exc, AppError):
        return EventError(code=exc.code, message=exc.message)
    _logger.error("node_unexpected_error", run_id=str(run_id), node_id=node_id, exc_info=exc)
    return _UNEXPECTED_NODE_ERROR


def is_retryable(exc: BaseException) -> bool:
    """Only upstream provider failures are retried."""
    return isinstance(exc, ProviderError)


class RunExecutor:
    """Executes one run. Create one instance per run."""

    def __init__(
        self,
        run_id: uuid.UUID,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        registry: NodeRegistry,
    ) -> None:
        """Bind the executor to a run and its dependencies."""
        self.run_id = run_id
        self._sessions = session_factory
        self._settings = settings
        self._registry = registry
        self._recorder = RunEventRecorder(run_id, 1)
        self._states: dict[str, _NodeState] = {}
        self._node_metrics: list[NodeMetrics] = []
        self._outputs: dict[str, Any] = {}
        self._project_id: uuid.UUID | None = None
        self._inputs: dict[str, Any] = {}
        self._secret_keys: frozenset[str] = frozenset()

    async def execute(self) -> None:
        """Run to a terminal state (idempotent for runs that are already terminal)."""
        graph = await self._start()
        if graph is None:
            return
        try:
            compiled = compile_graph(graph, self._registry)
        except GraphCompileError as exc:
            await self._skip_all([node.id for node in graph.nodes], SkipReason.RUN_FAILED)
            await self._finish(RunStatus.FAILED, EventError(code="invalid_graph", message=str(exc)))
            return
        self._secret_keys = frozenset(
            key for node in compiled.nodes for key in node.definition.secret_config_fields
        )
        status, error = await self._run_nodes(compiled)
        await self._finish(status, error)

    async def _start(self) -> FlowGraph | None:
        """Transition queued -> running under a row lock; returns the graph to execute."""
        async with self._sessions() as session, session.begin():
            run = await session.scalar(select(Run).where(Run.id == self.run_id).with_for_update())
            if run is None:
                raise PermanentJobError(f"Run {self.run_id} does not exist")
            self._recorder = await RunEventRecorder.for_run(session, run.id)
            if run.status in TERMINAL_RUN_STATUSES:
                return None
            if run.status == RunStatus.RUNNING:
                await self._fail_interrupted(session, run)
                return None
            if run.cancel_requested:
                await finish_run(
                    session, run, self._recorder, status=RunStatus.CANCELLED, error=CANCELLED_ERROR
                )
                return None
            graph = FlowGraph.model_validate(run.graph_snapshot)
            self._project_id = run.project_id
            self._inputs = dict(run.inputs)
            run.status = RunStatus.RUNNING
            run.started_at = utcnow()
            for node in graph.nodes:
                session.add(NodeRun(run_id=run.id, node_id=node.id, node_type=node.type))
            self._recorder.add(session, RunEventType.RUN_STARTED, status=RunStatus.RUNNING.value)
        return graph

    async def _fail_interrupted(self, session: AsyncSession, run: Run) -> None:
        """A previous worker died mid-run: close open node runs and fail the run."""
        open_nodes = await session.scalars(
            select(NodeRun).where(
                NodeRun.run_id == run.id,
                NodeRun.status.in_([NodeRunStatus.PENDING, NodeRunStatus.RUNNING]),
            )
        )
        for node_run in open_nodes:
            node_run.status = (
                NodeRunStatus.FAILED
                if node_run.status == NodeRunStatus.RUNNING
                else NodeRunStatus.SKIPPED
            )
            node_run.finished_at = utcnow()
            if node_run.status == NodeRunStatus.FAILED:
                node_run.error = _INTERRUPTED_ERROR.model_dump()
        await finish_run(
            session, run, self._recorder, status=RunStatus.FAILED, error=_INTERRUPTED_ERROR
        )

    async def _run_nodes(self, compiled: CompiledGraph) -> tuple[RunStatus, EventError | None]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._settings.run_timeout_seconds
        for position, node in enumerate(compiled.nodes):
            remaining_ids = [n.node_id for n in compiled.nodes[position:]]
            if await self._cancel_requested():
                await self._skip_all(remaining_ids, SkipReason.RUN_CANCELLED)
                return RunStatus.CANCELLED, CANCELLED_ERROR
            if loop.time() >= deadline:
                await self._skip_all(remaining_ids, SkipReason.RUN_FAILED)
                return RunStatus.FAILED, _RUN_TIMEOUT_ERROR
            inputs = self._resolve_inputs(node)
            if inputs is None:
                await self._skip_all([node.node_id], SkipReason.INACTIVE_BRANCH)
                continue
            outcome = await self._run_node(node, inputs, deadline)
            if outcome.status is NodeRunStatus.SUCCEEDED:
                continue
            await self._skip_all(
                remaining_ids[1:],
                SkipReason.RUN_CANCELLED
                if outcome.status is NodeRunStatus.CANCELLED
                else SkipReason.RUN_FAILED,
            )
            if outcome.status is NodeRunStatus.CANCELLED:
                return RunStatus.CANCELLED, CANCELLED_ERROR
            if outcome.run_timed_out:
                return RunStatus.FAILED, _RUN_TIMEOUT_ERROR
            error = outcome.error or _UNEXPECTED_NODE_ERROR
            return RunStatus.FAILED, EventError(
                code=error.code, message=f"Node '{node.node_id}' failed: {error.message}"
            )
        return RunStatus.SUCCEEDED, None

    def _resolve_inputs(self, node: CompiledNode) -> dict[str, Any] | None:
        """Collect input values; None when a required input is inactive (skip the node)."""
        inputs: dict[str, Any] = {}
        for port in node.definition.inputs:
            source = node.incoming.get(port.name)
            if source is None:
                continue
            source_id, source_port = source
            state = self._states.get(source_id)
            if (
                state is not None
                and state.status is NodeRunStatus.SUCCEEDED
                and source_port in state.outputs
            ):
                inputs[port.name] = state.outputs[source_port]
            elif port.required:
                return None
        return inputs

    async def _run_node(
        self, node: CompiledNode, inputs: dict[str, Any], deadline: float
    ) -> _NodeOutcome:
        loop = asyncio.get_running_loop()
        definition = node.definition
        node_timeout = definition.timeout_seconds or self._settings.node_default_timeout_seconds
        max_attempts = 1 + definition.max_retries
        logs: list[dict[str, Any]] = []
        started_at = utcnow()
        started = time.perf_counter()
        await self._node_started(node, redact(inputs, self._secret_keys), started_at)
        ctx = NodeExecutionContext(
            run_id=self.run_id,
            project_id=self._require_project_id(),
            node_id=node.node_id,
            settings=self._settings,
            session_factory=self._sessions,
            emit_log=self._log_emitter(node.node_id, logs),
            variables={RUN_INPUTS_VARIABLE: dict(self._inputs)},
        )
        attempt_number = 0
        while True:
            attempt_number += 1
            remaining = deadline - loop.time()
            budget = min(node_timeout, remaining)
            attempt = await self._attempt(node, ctx, inputs, budget)
            if attempt.status is _AttemptStatus.OK and attempt.result is not None:
                outcome = await self._node_succeeded(
                    node, attempt.result, inputs, started, attempt_number, logs
                )
                return outcome
            if attempt.status is _AttemptStatus.CANCELLED:
                return await self._node_finished(
                    node,
                    _NodeOutcome(NodeRunStatus.CANCELLED, CANCELLED_ERROR),
                    started,
                    attempt_number,
                    logs,
                )
            if attempt.status is _AttemptStatus.TIMEOUT:
                run_timed_out = remaining <= node_timeout
                error = (
                    _RUN_TIMEOUT_ERROR
                    if run_timed_out
                    else EventError(
                        code=_NODE_TIMEOUT_CODE,
                        message=f"The node exceeded its {node_timeout:g}s timeout",
                    )
                )
                return await self._node_finished(
                    node,
                    _NodeOutcome(NodeRunStatus.FAILED, error, run_timed_out),
                    started,
                    attempt_number,
                    logs,
                )
            exc = attempt.error or RuntimeError("unknown node failure")
            error = normalize_error(exc, run_id=self.run_id, node_id=node.node_id)
            if is_retryable(exc) and attempt_number < max_attempts:
                await ctx.emit_log(
                    "warning",
                    f"Attempt {attempt_number} failed ({error.code}): {error.message}; retrying",
                )
                await asyncio.sleep(
                    max(0.0, min(self._settings.node_retry_backoff_seconds, deadline - loop.time()))
                )
                continue
            return await self._node_finished(
                node, _NodeOutcome(NodeRunStatus.FAILED, error), started, attempt_number, logs
            )

    async def _attempt(
        self,
        node: CompiledNode,
        ctx: NodeExecutionContext,
        inputs: dict[str, Any],
        budget: float,
    ) -> _Attempt:
        """Run one attempt as a task, polling for cancellation until done or timed out."""
        if budget <= 0:
            return _Attempt(_AttemptStatus.TIMEOUT)
        loop = asyncio.get_running_loop()
        ends_at = loop.time() + budget
        task = asyncio.create_task(node.handler.execute(ctx, node.config, dict(inputs)))
        try:
            while True:
                wait = min(self._settings.run_cancel_poll_interval_seconds, ends_at - loop.time())
                if wait <= 0:
                    return _Attempt(_AttemptStatus.TIMEOUT)
                done, _ = await asyncio.wait({task}, timeout=wait)
                if done:
                    if task.cancelled():
                        return _Attempt(_AttemptStatus.CANCELLED)
                    error = task.exception()
                    if error is not None:
                        return _Attempt(_AttemptStatus.ERROR, error=error)
                    return _Attempt(_AttemptStatus.OK, result=task.result())
                if await self._cancel_requested():
                    return _Attempt(_AttemptStatus.CANCELLED)
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    async def _node_succeeded(
        self,
        node: CompiledNode,
        result: NodeResult,
        inputs: dict[str, Any],
        started: float,
        attempts: int,
        logs: list[dict[str, Any]],
    ) -> _NodeOutcome:
        allowed = {port.name for port in node.definition.outputs}
        unknown = sorted(set(result.outputs) - allowed)
        try:
            outputs: dict[str, Any] = to_jsonable_python(result.outputs)
        except PydanticSerializationError:
            unknown = unknown or ["<unserializable>"]
            outputs = {}
        if unknown:
            error = EventError(
                code=_INVALID_OUTPUT_CODE,
                message=f"The node produced invalid outputs: {', '.join(unknown)}",
            )
            return await self._node_finished(
                node, _NodeOutcome(NodeRunStatus.FAILED, error), started, attempts, logs
            )
        self._states[node.node_id] = _NodeState(NodeRunStatus.SUCCEEDED, outputs)
        self._node_metrics.append(result.metrics)
        if node.definition.type == OUTPUT_NODE_TYPE:
            self._outputs[node.node_id] = inputs.get(OUTPUT_VALUE_PORT)
        return await self._node_finished(
            node,
            _NodeOutcome(NodeRunStatus.SUCCEEDED),
            started,
            attempts,
            logs,
            outputs=outputs,
            metrics=result.metrics,
        )

    async def _node_started(
        self, node: CompiledNode, redacted_inputs: dict[str, Any], started_at: datetime
    ) -> None:
        async with self._sessions() as session, session.begin():
            node_run = await self._node_run(session, node.node_id)
            node_run.status = NodeRunStatus.RUNNING
            node_run.started_at = started_at
            node_run.inputs = redacted_inputs
            self._recorder.add(
                session,
                RunEventType.NODE_STARTED,
                node_id=node.node_id,
                status=NodeRunStatus.RUNNING.value,
                payload={"node_type": node.definition.type},
            )

    async def _node_finished(
        self,
        node: CompiledNode,
        outcome: _NodeOutcome,
        started: float,
        attempts: int,
        logs: list[dict[str, Any]],
        *,
        outputs: dict[str, Any] | None = None,
        metrics: NodeMetrics | None = None,
    ) -> _NodeOutcome:
        if outcome.status is not NodeRunStatus.SUCCEEDED:
            self._states[node.node_id] = _NodeState(outcome.status)
        duration_ms = (time.perf_counter() - started) * 1000
        node_metrics = metrics or NodeMetrics()
        event_type = {
            NodeRunStatus.SUCCEEDED: RunEventType.NODE_SUCCEEDED,
            NodeRunStatus.FAILED: RunEventType.NODE_FAILED,
            NodeRunStatus.CANCELLED: RunEventType.NODE_CANCELLED,
        }[outcome.status]
        async with self._sessions() as session, session.begin():
            node_run = await self._node_run(session, node.node_id)
            node_run.status = outcome.status
            node_run.outputs = redact(outputs, self._secret_keys) if outputs is not None else None
            node_run.error = outcome.error.model_dump() if outcome.error else None
            node_run.metrics = node_metrics.model_dump()
            node_run.logs = list(logs)
            node_run.attempts = attempts
            node_run.duration_ms = duration_ms
            node_run.finished_at = utcnow()
            self._recorder.add(
                session,
                event_type,
                node_id=node.node_id,
                status=outcome.status.value,
                payload={
                    "node_type": node.definition.type,
                    "active_ports": sorted(outputs) if outputs is not None else [],
                },
                error=outcome.error,
                metrics=node_event_metrics(node_metrics, duration_ms),
            )
        return outcome

    async def _skip_all(self, node_ids: list[str], reason: SkipReason) -> None:
        if not node_ids:
            return
        async with self._sessions() as session, session.begin():
            for node_id in node_ids:
                self._states[node_id] = _NodeState(NodeRunStatus.SKIPPED)
                node_run = await self._node_run(session, node_id)
                node_run.status = NodeRunStatus.SKIPPED
                node_run.finished_at = utcnow()
                self._recorder.add(
                    session,
                    RunEventType.NODE_SKIPPED,
                    node_id=node_id,
                    status=NodeRunStatus.SKIPPED.value,
                    payload={"reason": reason.value},
                )

    async def _finish(self, status: RunStatus, error: EventError | None) -> None:
        async with self._sessions() as session, session.begin():
            run = await session.scalar(select(Run).where(Run.id == self.run_id).with_for_update())
            if run is None:
                raise PermanentJobError(f"Run {self.run_id} disappeared during execution")
            finished_at = utcnow()
            duration_ms = (finished_at - (run.started_at or finished_at)).total_seconds() * 1000
            metrics: EventMetrics = aggregate_run_metrics(self._node_metrics, duration_ms)
            await finish_run(
                session,
                run,
                self._recorder,
                status=status,
                error=error,
                outputs=redact(self._outputs, self._secret_keys),
                metrics=metrics,
            )
        _logger.info("run_finished", run_id=str(self.run_id), status=status.value)

    async def _cancel_requested(self) -> bool:
        async with self._sessions() as session:
            return bool(
                await session.scalar(select(Run.cancel_requested).where(Run.id == self.run_id))
            )

    async def _node_run(self, session: AsyncSession, node_id: str) -> NodeRun:
        node_run = await session.scalar(
            select(NodeRun).where(NodeRun.run_id == self.run_id, NodeRun.node_id == node_id)
        )
        if node_run is None:
            raise PermanentJobError(f"Node run '{node_id}' is missing for run {self.run_id}")
        return node_run

    def _log_emitter(self, node_id: str, logs: list[dict[str, Any]]) -> LogEmitter:
        async def emit_log(level: str, message: str) -> None:
            timestamp = utcnow()
            logs.append({"ts": timestamp.isoformat(), "level": level, "message": message})
            async with self._sessions() as session, session.begin():
                self._recorder.add(
                    session,
                    RunEventType.NODE_LOG,
                    node_id=node_id,
                    payload={"level": level, "message": message},
                )

        return emit_log

    def _require_project_id(self) -> uuid.UUID:
        if self._project_id is None:
            raise PermanentJobError("Run was not started")
        return self._project_id


async def execute_run(
    run_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    registry: NodeRegistry | None = None,
) -> None:
    """Execute one run to completion (see module docstring)."""
    await RunExecutor(run_id, session_factory, settings, registry or get_node_registry()).execute()


async def handle_execute_run_job(
    payload: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    """Job handler for ``JobKind.EXECUTE_RUN`` (payload ``{"run_id": "<uuid>"}``)."""
    try:
        run_id = uuid.UUID(str(payload["run_id"]))
    except (KeyError, ValueError) as exc:
        raise PermanentJobError("execute_run job payload has no valid run_id") from exc
    await execute_run(run_id, session_factory, settings)
