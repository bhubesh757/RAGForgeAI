"""Background job contract: job kinds and the handler signature.

Producers call ``app.jobs.queue.enqueue_job(session, kind, payload, project_id)`` inside
their transaction. The worker (``python -m app.worker``) claims jobs and dispatches them
to the handler registered for ``kind`` in ``app.jobs.handlers``.
"""

from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings


class JobKind(StrEnum):
    """All job kinds known to the worker."""

    INGEST_DOCUMENT = "ingest_document"
    EXECUTE_RUN = "execute_run"
    RUN_EVALUATION = "run_evaluation"
    SYNC_SOURCE = "sync_source"  # v0.5: website source import / re-sync


class PermanentJobError(Exception):
    """Raised by a handler when retrying cannot succeed (job fails immediately)."""


JobHandler = Callable[[dict[str, Any], async_sessionmaker[AsyncSession], Settings], Awaitable[None]]
"""``await handler(payload, session_factory, settings)``; raising triggers retry/backoff."""
