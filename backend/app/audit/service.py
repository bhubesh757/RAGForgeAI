"""Record and list audit events. Metadata is allow-listed so secrets can never be stored."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_ip import client_ip
from app.core.config import get_settings
from app.db.models import AuditEvent, User

ALLOWED_METADATA_KEYS = frozenset(
    {
        "name",
        "scopes",
        "prefix",
        "slug",
        "kind",
        "enabled",
        "rate_limit_per_minute",
        "rate_limit_per_min",
        "daily_message_cap",
        "version",
    }
)
_MAX_STRING = 200


def _clean(value: Any) -> Any:
    if isinstance(value, bool | int | float) or value is None:
        return value
    if isinstance(value, str):
        return value[:_MAX_STRING]
    if isinstance(value, list | tuple):
        return [_clean(item) for item in value[:20] if isinstance(item, str | int | bool)]
    return str(value)[:_MAX_STRING]


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Keep only allow-listed keys with scalar (or short list) values."""
    return {k: _clean(v) for k, v in (metadata or {}).items() if k in ALLOWED_METADATA_KEYS}


async def record_audit(
    session: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID | str | None,
    metadata: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    """Append one event to the session (no commit)."""
    ip: str | None = None
    request_id: str | None = None
    if request is not None:
        ip = client_ip(request, get_settings())[:64]
        value = getattr(request.state, "request_id", None)
        request_id = value[:64] if isinstance(value, str) else None
    session.add(
        AuditEvent(
            project_id=project_id,
            actor_user_id=actor_user_id,
            action=action[:64],
            target_type=target_type[:32],
            target_id=str(target_id)[:64] if target_id is not None else None,
            ip=ip,
            request_id=request_id,
            event_metadata=sanitize_metadata(metadata),
        )
    )


async def list_events(
    session: AsyncSession, project_id: uuid.UUID, *, limit: int, before: datetime | None
) -> list[tuple[AuditEvent, str | None]]:
    """Newest-first events of a project with the actor's email."""
    query = (
        select(AuditEvent, User.email)
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .where(AuditEvent.project_id == project_id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
        .limit(limit)
    )
    if before is not None:
        query = query.where(AuditEvent.created_at < before)
    return [(event, email) for event, email in (await session.execute(query)).all()]
