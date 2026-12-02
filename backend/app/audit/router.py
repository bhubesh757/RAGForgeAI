"""Audit log read route (JWT, project-scoped). There is deliberately no write/delete route."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import DbSession
from app.audit import service
from app.auth.dependencies import CurrentUser
from app.projects.access import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}/audit-events", tags=["audit"])


class AuditEventOut(BaseModel):
    """One audit event."""

    id: uuid.UUID
    action: str
    target_type: str
    target_id: str | None
    actor_email: str | None
    ip: str | None
    created_at: datetime
    metadata: dict[str, Any]


class AuditEventList(BaseModel):
    """List wrapper."""

    items: list[AuditEventOut]


@router.get("", response_model=AuditEventList)
async def list_audit_events(
    project_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before: datetime | None = None,
) -> AuditEventList:
    """Newest-first audit events; pass ``before`` (a created_at) to page."""
    project = await get_accessible_project(session, project_id, user)
    rows = await service.list_events(session, project.id, limit=limit, before=before)
    return AuditEventList(
        items=[
            AuditEventOut(
                id=event.id,
                action=event.action,
                target_type=event.target_type,
                target_id=event.target_id,
                actor_email=email,
                ip=event.ip,
                created_at=event.created_at,
                metadata=event.event_metadata,
            )
            for event, email in rows
        ]
    )
