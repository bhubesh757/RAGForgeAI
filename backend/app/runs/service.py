"""Run history, detail, events and cancellation (project-scoped)."""

import uuid

from sqlalchemy import nulls_last, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.db.models import NodeRun, Run, RunEventRecord, RunSource, RunStatus, User
from app.projects.access import get_accessible_project
from app.runs.schemas import NodeRunOut, RunDetail, RunOut
from app.runtime.events import RunEvent
from app.runtime.lifecycle import CANCELLED_ERROR, TERMINAL_RUN_STATUSES, finish_run
from app.runtime.recorder import RunEventRecorder, event_from_record


async def get_project_run(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Run:
    """Load a run inside a project visible to the caller, or raise 404."""
    project = await get_accessible_project(session, project_id, user)
    statement = select(Run).where(Run.id == run_id, Run.project_id == project.id)
    if lock:
        statement = statement.with_for_update()
    run = await session.scalar(statement)
    if run is None:
        raise NotFoundError("Run not found")
    return run


async def list_runs(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    settings: Settings,
    *,
    flow_id: uuid.UUID | None = None,
    source: RunSource | None = None,
) -> list[Run]:
    """Newest runs in a project, optionally filtered by flow and source."""
    project = await get_accessible_project(session, project_id, user)
    statement = select(Run).where(Run.project_id == project.id)
    if flow_id is not None:
        statement = statement.where(Run.flow_id == flow_id)
    if source is not None:
        statement = statement.where(Run.source == source)
    result = await session.scalars(
        statement.order_by(Run.created_at.desc(), Run.id).limit(settings.runs_list_limit)
    )
    return list(result)


async def get_run_detail(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> RunDetail:
    """A run with its node traces (execution order, then not-started nodes)."""
    run = await get_project_run(session, user, project_id, run_id)
    node_runs = await session.scalars(
        select(NodeRun)
        .where(NodeRun.run_id == run.id)
        .order_by(nulls_last(NodeRun.started_at.asc()), NodeRun.node_id)
    )
    return RunDetail(
        **RunOut.model_validate(run).model_dump(),
        node_runs=[NodeRunOut.model_validate(node_run) for node_run in node_runs],
    )


async def list_events_after(session: AsyncSession, run_id: uuid.UUID, after: int) -> list[RunEvent]:
    """Events of a run with ``sequence > after`` in order (no access check)."""
    records = await session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run_id, RunEventRecord.sequence > after)
        .order_by(RunEventRecord.sequence)
    )
    return [event_from_record(record) for record in records]


async def cancel_run(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> Run:
    """Cancel a queued run immediately, or request cooperative cancellation of a running one.

    Terminal runs are returned unchanged.
    """
    run = await get_project_run(session, user, project_id, run_id, lock=True)
    if run.status in TERMINAL_RUN_STATUSES:
        return run
    run.cancel_requested = True
    if run.status == RunStatus.QUEUED:
        recorder = await RunEventRecorder.for_run(session, run.id)
        await finish_run(session, run, recorder, status=RunStatus.CANCELLED, error=CANCELLED_ERROR)
    await session.flush()
    await session.refresh(run)
    return run
