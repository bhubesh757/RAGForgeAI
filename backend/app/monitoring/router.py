"""Monitoring routes: aggregated run metrics and recent failures per project."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbSession
from app.auth.dependencies import CurrentUser
from app.db.models import RunSource
from app.monitoring import service
from app.monitoring.schemas import FailureList, MonitoringSummary, Window

router = APIRouter(prefix="/projects/{project_id}/monitoring", tags=["monitoring"])


@router.get("/summary", response_model=MonitoringSummary, response_model_by_alias=True)
async def summary(
    project_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    window: Window = Window.H24,
    source: RunSource | None = None,
    flow_id: uuid.UUID | None = None,
    deployment_id: uuid.UUID | None = None,
) -> MonitoringSummary:
    """Totals, time series, breakdowns, top errors and feedback for a window."""
    return await service.get_summary(
        session,
        user,
        project_id,
        window=window,
        source=source,
        flow_id=flow_id,
        deployment_id=deployment_id,
    )


@router.get("/failures", response_model=FailureList)
async def failures(
    project_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    window: Window = Window.H24,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> FailureList:
    """Most recent failed runs."""
    return await service.list_failures(session, user, project_id, window=window, limit=limit)
