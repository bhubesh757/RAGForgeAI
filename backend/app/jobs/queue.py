"""PostgreSQL job queue (ADR 0002): enqueue, claim with SKIP LOCKED, complete, retry."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models import Job, JobStatus
from app.jobs.contract import JobKind

_LOCK_EXPIRED_ERROR = "Job lock expired after its final attempt (worker crashed or timed out)"


@dataclass(frozen=True)
class ClaimedJob:
    """Immutable snapshot of a claimed job handed to the worker."""

    id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int


async def enqueue_job(
    session: AsyncSession,
    kind: JobKind,
    payload: dict[str, Any],
    project_id: uuid.UUID | None,
    *,
    max_attempts: int | None = None,
) -> Job:
    """Insert a queued job in the caller's transaction (committed with the domain row)."""
    job = Job(
        kind=kind.value,
        payload=payload,
        status=JobStatus.QUEUED,
        attempts=0,
        max_attempts=max_attempts or get_settings().job_max_attempts,
        project_id=project_id,
        run_after=utcnow(),
    )
    session.add(job)
    await session.flush()
    return job


def retry_delay_seconds(attempts: int, settings: Settings) -> float:
    """Exponential backoff after ``attempts`` failed attempts, capped."""
    delay = settings.job_retry_backoff_base_seconds * (2 ** max(0, attempts - 1))
    return float(min(delay, settings.job_retry_backoff_max_seconds))


async def claim_next_job(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, worker_id: str
) -> ClaimedJob | None:
    """Claim the next due job (or a job whose lock went stale); None when idle."""
    while True:
        async with session_factory() as session, session.begin():
            now = utcnow()
            stale_before = now - timedelta(seconds=settings.job_lock_timeout_seconds)
            job = await session.scalar(
                select(Job)
                .where(
                    or_(
                        (Job.status == JobStatus.QUEUED) & (Job.run_after <= now),
                        (Job.status == JobStatus.RUNNING) & (Job.locked_at < stale_before),
                    )
                )
                .order_by(Job.run_after, Job.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return None
            if job.status == JobStatus.RUNNING and job.attempts >= job.max_attempts:
                job.status = JobStatus.FAILED
                job.last_error = _LOCK_EXPIRED_ERROR
                job.locked_at = None
                job.locked_by = None
                continue
            job.status = JobStatus.RUNNING
            job.attempts += 1
            job.locked_at = now
            job.locked_by = worker_id
            return ClaimedJob(
                id=job.id,
                kind=job.kind,
                payload=dict(job.payload),
                attempts=job.attempts,
                max_attempts=job.max_attempts,
            )


async def complete_job(
    session_factory: async_sessionmaker[AsyncSession], job: ClaimedJob, worker_id: str
) -> None:
    """Mark a job succeeded (only if this worker still holds its lock)."""
    async with session_factory() as session, session.begin():
        await session.execute(
            update(Job)
            .where(Job.id == job.id, Job.locked_by == worker_id)
            .values(status=JobStatus.SUCCEEDED, locked_at=None, locked_by=None, last_error=None)
        )


async def fail_job(
    session_factory: async_sessionmaker[AsyncSession],
    job: ClaimedJob,
    worker_id: str,
    error: str,
    *,
    permanent: bool,
    settings: Settings,
) -> JobStatus:
    """Record a failure: retry later with backoff, or fail for good. Returns the new status."""
    final = permanent or job.attempts >= job.max_attempts
    status = JobStatus.FAILED if final else JobStatus.QUEUED
    values: dict[str, Any] = {
        "status": status,
        "locked_at": None,
        "locked_by": None,
        "last_error": error[: settings.job_error_max_chars],
    }
    if not final:
        values["run_after"] = utcnow() + timedelta(
            seconds=retry_delay_seconds(job.attempts, settings)
        )
    async with session_factory() as session, session.begin():
        await session.execute(
            update(Job).where(Job.id == job.id, Job.locked_by == worker_id).values(**values)
        )
    return status
