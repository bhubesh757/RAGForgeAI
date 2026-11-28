"""PostgreSQL job queue: claim, retry/backoff, permanent failure, stale locks, SKIP LOCKED."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Job, JobStatus
from app.jobs.contract import JobKind, PermanentJobError
from app.jobs.queue import claim_next_job, enqueue_job
from app.jobs.worker import run_pending_jobs

pytestmark = pytest.mark.integration

SessionFactory = async_sessionmaker[AsyncSession]
KIND = JobKind.INGEST_DOCUMENT


async def _enqueue(session_factory: SessionFactory, payload: dict[str, Any], **kwargs: Any) -> Job:
    async with session_factory() as session:
        job = await enqueue_job(session, KIND, payload, None, **kwargs)
        await session.commit()
        return job


async def _job(session_factory: SessionFactory, job: Job) -> Job:
    async with session_factory() as session:
        found = await session.get(Job, job.id)
        assert found is not None
        return found


async def test_successful_job(session_factory: SessionFactory, settings: Settings) -> None:
    seen: list[dict[str, Any]] = []

    async def handler(payload: dict[str, Any], sf: SessionFactory, s: Settings) -> None:
        seen.append(payload)

    job = await _enqueue(session_factory, {"n": 1})
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 1
    stored = await _job(session_factory, job)
    assert stored.status == JobStatus.SUCCEEDED
    assert stored.attempts == 1
    assert stored.locked_by is None
    assert seen == [{"n": 1}]
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 0


async def test_retry_with_backoff_then_final_failure(
    session_factory: SessionFactory, settings: Settings
) -> None:
    async def handler(payload: dict[str, Any], sf: SessionFactory, s: Settings) -> None:
        raise RuntimeError("transient")

    job = await _enqueue(session_factory, {}, max_attempts=2)
    before = utcnow()
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 1
    stored = await _job(session_factory, job)
    assert stored.status == JobStatus.QUEUED
    assert stored.attempts == 1
    assert stored.last_error == "RuntimeError: transient"
    assert stored.run_after >= before + timedelta(seconds=settings.job_retry_backoff_base_seconds)
    # not due yet -> not claimed
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 0
    async with session_factory() as session:
        await session.execute(update(Job).where(Job.id == job.id).values(run_after=utcnow()))
        await session.commit()
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 1
    stored = await _job(session_factory, job)
    assert stored.status == JobStatus.FAILED
    assert stored.attempts == 2


async def test_permanent_error_fails_immediately(
    session_factory: SessionFactory, settings: Settings
) -> None:
    async def handler(payload: dict[str, Any], sf: SessionFactory, s: Settings) -> None:
        raise PermanentJobError("bad payload")

    job = await _enqueue(session_factory, {})
    await run_pending_jobs(session_factory, settings, handlers={KIND: handler})
    stored = await _job(session_factory, job)
    assert (stored.status, stored.attempts, stored.last_error) == (
        JobStatus.FAILED,
        1,
        "bad payload",
    )


async def test_unknown_kind_fails_permanently(
    session_factory: SessionFactory, settings: Settings
) -> None:
    job = await _enqueue(session_factory, {})
    await run_pending_jobs(session_factory, settings, handlers={})
    stored = await _job(session_factory, job)
    assert stored.status == JobStatus.FAILED
    assert stored.last_error is not None
    assert "No handler" in stored.last_error


async def test_stale_lock_is_reclaimed(session_factory: SessionFactory, settings: Settings) -> None:
    ran: list[int] = []

    async def handler(payload: dict[str, Any], sf: SessionFactory, s: Settings) -> None:
        ran.append(1)

    stale = await _enqueue(session_factory, {"stale": True})
    exhausted = await _enqueue(session_factory, {"exhausted": True}, max_attempts=1)
    fresh = await _enqueue(session_factory, {"fresh": True})
    old = utcnow() - timedelta(seconds=settings.job_lock_timeout_seconds + 60)
    async with session_factory() as session:
        for job, locked_at in ((stale, old), (exhausted, old), (fresh, utcnow())):
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(status=JobStatus.RUNNING, attempts=1, locked_at=locked_at, locked_by="dead")
            )
        await session.commit()
    assert await run_pending_jobs(session_factory, settings, handlers={KIND: handler}) == 1
    assert (await _job(session_factory, stale)).status == JobStatus.SUCCEEDED
    assert (await _job(session_factory, stale)).attempts == 2
    exhausted_row = await _job(session_factory, exhausted)
    assert exhausted_row.status == JobStatus.FAILED
    assert exhausted_row.last_error is not None
    assert "lock expired" in exhausted_row.last_error
    assert (await _job(session_factory, fresh)).status == JobStatus.RUNNING  # still owned


async def test_claim_skips_rows_locked_by_another_worker(
    session_factory: SessionFactory, settings: Settings
) -> None:
    first = await _enqueue(session_factory, {"i": 1})
    second = await _enqueue(session_factory, {"i": 2})
    async with session_factory() as holder, holder.begin():
        await holder.execute(select(Job).where(Job.id == first.id).with_for_update())
        claimed = await claim_next_job(session_factory, settings, "worker-b")
        assert claimed is not None
        assert claimed.id == second.id
        assert await claim_next_job(session_factory, settings, "worker-c") is None
