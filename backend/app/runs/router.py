"""Run history, detail, events, cancellation and SSE streaming routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, status
from sse_starlette import EventSourceResponse

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.db.models import RunSource
from app.db.session import get_session_factory
from app.runs import service
from app.runs.schemas import RunDetail, RunEventList, RunOut, RunSummary, RunSummaryList
from app.runs.stream import resolve_resume_point, stream_run_events

router = APIRouter(prefix="/projects/{project_id}/runs", tags=["runs"])


@router.get("", response_model=RunSummaryList)
async def list_runs(
    project_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    flow_id: uuid.UUID | None = None,
    source: RunSource | None = None,
) -> RunSummaryList:
    """Run history, newest first."""
    runs = await service.list_runs(
        session, user, project_id, settings, flow_id=flow_id, source=source
    )
    return RunSummaryList(items=[RunSummary.model_validate(run) for run in runs])


@router.get("/{run_id}", response_model=RunDetail)
async def get_run(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RunDetail:
    """A run with per-node traces."""
    return await service.get_run_detail(session, user, project_id, run_id)


@router.get("/{run_id}/events", response_model=RunEventList)
async def list_events(
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    after: Annotated[int, Query(ge=0)] = 0,
) -> RunEventList:
    """Persisted events with ``sequence > after``."""
    run = await service.get_project_run(session, user, project_id, run_id)
    return RunEventList(items=await service.list_events_after(session, run.id, after))


@router.post("/{run_id}/cancel", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
async def cancel_run(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RunOut:
    """Cancel a queued run or request cancellation of a running one."""
    run = await service.cancel_run(session, user, project_id, run_id)
    await session.commit()
    return RunOut.model_validate(run)


@router.get("/{run_id}/stream", response_class=EventSourceResponse)
async def stream_run(
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    after: Annotated[int | None, Query(ge=0)] = None,
    last_event_id: Annotated[str | None, Header()] = None,
) -> EventSourceResponse:
    """SSE stream of run events (resumable via ``Last-Event-ID`` or ``?after=``)."""
    run = await service.get_project_run(session, user, project_id, run_id)
    await session.commit()  # release the request's connection before streaming
    return EventSourceResponse(
        stream_run_events(
            get_session_factory(),
            settings,
            run.id,
            resolve_resume_point(last_event_id, after),
        ),
        ping=int(settings.sse_keepalive_seconds),
    )
