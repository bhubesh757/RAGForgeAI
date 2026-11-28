"""Server-Sent Events stream tailing ``run_events`` for one run.

Each poll uses a short-lived session, so no DB connection is held for the life of the
stream. The stream ends after a terminal run event.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sse_starlette import ServerSentEvent

from app.core.config import Settings
from app.db.models import Run
from app.runs.service import list_events_after
from app.runtime.events import TERMINAL_RUN_EVENTS, RunEvent
from app.runtime.lifecycle import TERMINAL_RUN_STATUSES


def resolve_resume_point(last_event_id: str | None, after: int | None) -> int:
    """``Last-Event-ID`` (reconnect) wins over ``?after=``; defaults to 0 (from the start)."""
    if last_event_id is not None and last_event_id.strip().isdigit():
        return int(last_event_id.strip())
    return max(after or 0, 0)


def to_sse(event: RunEvent) -> ServerSentEvent:
    """Encode an event as an SSE message (``id`` = sequence, ``event`` = type)."""
    return ServerSentEvent(
        id=str(event.sequence), event=event.type.value, data=event.model_dump_json()
    )


async def stream_run_events(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    run_id: uuid.UUID,
    after: int,
) -> AsyncIterator[ServerSentEvent]:
    """Yield events after ``after`` until the run's terminal event has been sent."""
    cursor = after
    while True:
        async with session_factory() as session:
            events = await list_events_after(session, run_id, cursor)
            status = (
                None if events else await session.scalar(select(Run.status).where(Run.id == run_id))
            )
        for event in events:
            cursor = event.sequence
            yield to_sse(event)
            if event.type in TERMINAL_RUN_EVENTS:
                return
        if not events and (status is None or status in TERMINAL_RUN_STATUSES):
            return
        await asyncio.sleep(settings.sse_poll_interval_seconds)
