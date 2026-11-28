"""Terminal run transitions shared by the executor and the cancel endpoint.

Source-specific completion hooks (e.g. finalizing the playground assistant message) run
in the same transaction as the terminal transition, so they can never be missed.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import Run, RunSource, RunStatus
from app.playground.completion import finalize_playground_message
from app.runtime.events import EventError, EventMetrics, RunEventType
from app.runtime.recorder import RunEventRecorder

RunCompletionHook = Callable[[AsyncSession, Run], Awaitable[None]]

_COMPLETION_HOOKS: dict[RunSource, RunCompletionHook] = {
    RunSource.PLAYGROUND: finalize_playground_message,
}

_TERMINAL_EVENT: dict[RunStatus, RunEventType] = {
    RunStatus.SUCCEEDED: RunEventType.RUN_SUCCEEDED,
    RunStatus.FAILED: RunEventType.RUN_FAILED,
    RunStatus.CANCELLED: RunEventType.RUN_CANCELLED,
}

TERMINAL_RUN_STATUSES = frozenset(_TERMINAL_EVENT)

CANCELLED_ERROR = EventError(code="cancelled", message="The run was cancelled")


async def finish_run(
    session: AsyncSession,
    run: Run,
    recorder: RunEventRecorder,
    *,
    status: RunStatus,
    error: EventError | None = None,
    outputs: dict[str, Any] | None = None,
    metrics: EventMetrics | None = None,
) -> None:
    """Move ``run`` to a terminal status, record the terminal event and run hooks."""
    finished_at = utcnow()
    if metrics is None:
        started = run.started_at or finished_at
        metrics = EventMetrics(duration_ms=(finished_at - started).total_seconds() * 1000)
    run.status = status
    run.finished_at = finished_at
    run.error = error.model_dump() if error else None
    run.outputs = outputs
    run.metrics = metrics.model_dump()
    recorder.add(
        session,
        _TERMINAL_EVENT[status],
        status=status.value,
        payload={"outputs": outputs} if outputs is not None else {},
        error=error,
        metrics=metrics,
    )
    hook = _COMPLETION_HOOKS.get(RunSource(run.source))
    if hook is not None:
        await hook(session, run)
