"""Appends ordered :class:`RunEvent` rows with a strictly increasing per-run sequence.

A run has a single writer at a time (the API while queued, under a row lock; the worker
while running, under the job lock), so the next sequence is read once and then counted.
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import RunEventRecord
from app.runtime.events import EventError, EventMetrics, RunEvent, RunEventType


class RunEventRecorder:
    """Adds events for one run to the caller's session (the caller commits)."""

    def __init__(self, run_id: uuid.UUID, next_sequence: int) -> None:
        """Create a recorder that will assign ``next_sequence`` to the next event."""
        self.run_id = run_id
        self._next_sequence = next_sequence

    @classmethod
    async def for_run(cls, session: AsyncSession, run_id: uuid.UUID) -> "RunEventRecorder":
        """Create a recorder continuing after the run's last persisted event."""
        last = await session.scalar(
            select(func.max(RunEventRecord.sequence)).where(RunEventRecord.run_id == run_id)
        )
        return cls(run_id, (last or 0) + 1)

    def add(
        self,
        session: AsyncSession,
        event_type: RunEventType,
        *,
        node_id: str | None = None,
        status: str | None = None,
        payload: dict[str, Any] | None = None,
        error: EventError | None = None,
        metrics: EventMetrics | None = None,
    ) -> RunEvent:
        """Stage one event in ``session`` and return it."""
        event = RunEvent(
            run_id=self.run_id,
            sequence=self._next_sequence,
            timestamp=utcnow(),
            type=event_type,
            node_id=node_id,
            status=status,
            payload=payload or {},
            error=error,
            metrics=metrics,
        )
        self._next_sequence += 1
        session.add(
            RunEventRecord(
                run_id=event.run_id,
                sequence=event.sequence,
                type=event.type.value,
                node_id=event.node_id,
                status=event.status,
                payload=event.payload,
                error=event.error.model_dump() if event.error else None,
                metrics=event.metrics.model_dump() if event.metrics else None,
                timestamp=event.timestamp,
            )
        )
        return event


def event_from_record(record: RunEventRecord) -> RunEvent:
    """Convert a persisted row back into the public event schema."""
    return RunEvent(
        run_id=record.run_id,
        sequence=record.sequence,
        timestamp=record.timestamp,
        type=RunEventType(record.type),
        node_id=record.node_id,
        status=record.status,
        payload=record.payload,
        error=EventError.model_validate(record.error) if record.error else None,
        metrics=EventMetrics.model_validate(record.metrics) if record.metrics else None,
    )
