"""Worker loop: claims jobs and dispatches them to registered handlers."""

import asyncio
import os
import socket
import uuid
from collections.abc import Mapping

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.jobs.contract import JobHandler, PermanentJobError
from app.jobs.handlers import JOB_HANDLERS
from app.jobs.queue import ClaimedJob, claim_next_job, complete_job, fail_job
from app.observability.logging import get_logger

_logger = get_logger(__name__)


def make_worker_id() -> str:
    """Unique id for this worker process (host:pid:random)."""
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


async def process_job(
    job: ClaimedJob,
    handlers: Mapping[str, JobHandler],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    worker_id: str,
) -> None:
    """Run one claimed job and record success, retry or permanent failure."""
    log = _logger.bind(job_id=str(job.id), kind=job.kind, attempt=job.attempts)
    handler = handlers.get(job.kind)
    if handler is None:
        await fail_job(
            session_factory,
            job,
            worker_id,
            f"No handler registered for job kind '{job.kind}'",
            permanent=True,
            settings=settings,
        )
        log.error("job_unknown_kind")
        return
    try:
        await handler(job.payload, session_factory, settings)
    except PermanentJobError as exc:
        await fail_job(session_factory, job, worker_id, str(exc), permanent=True, settings=settings)
        log.warning("job_failed_permanently", error=str(exc))
    except Exception as exc:
        status = await fail_job(
            session_factory,
            job,
            worker_id,
            f"{type(exc).__name__}: {exc}",
            permanent=False,
            settings=settings,
        )
        log.exception("job_failed", next_status=status.value)
    else:
        await complete_job(session_factory, job, worker_id)
        log.info("job_succeeded")


async def run_pending_jobs(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    handlers: Mapping[str, JobHandler] | None = None,
    worker_id: str | None = None,
    stop_event: asyncio.Event | None = None,
) -> int:
    """Process due jobs until none are claimable (or ``stop_event`` is set); returns count."""
    active_handlers = JOB_HANDLERS if handlers is None else handlers
    owner = worker_id or make_worker_id()
    processed = 0
    while stop_event is None or not stop_event.is_set():
        job = await claim_next_job(session_factory, settings, owner)
        if job is None:
            break
        await process_job(job, active_handlers, session_factory, settings, owner)
        processed += 1
    return processed


async def run_worker(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    stop_event: asyncio.Event,
) -> None:
    """Poll for jobs until ``stop_event`` is set; the in-flight job always completes."""
    worker_id = make_worker_id()
    _logger.info("worker_started", worker_id=worker_id)
    while not stop_event.is_set():
        try:
            processed = await run_pending_jobs(
                session_factory, settings, worker_id=worker_id, stop_event=stop_event
            )
        except (SQLAlchemyError, OSError):
            _logger.exception("worker_poll_failed")
            processed = 0
        if processed == 0:
            try:
                await asyncio.wait_for(stop_event.wait(), settings.job_poll_interval_seconds)
            except TimeoutError:
                continue
    _logger.info("worker_stopped", worker_id=worker_id)
