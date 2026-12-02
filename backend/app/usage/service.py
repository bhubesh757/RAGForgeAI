"""Daily usage counters. Writers never commit; the caller owns the transaction."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UsageDaily

_NIL = "00000000-0000-0000-0000-000000000000"

_UPSERT = text(
    f"""
    INSERT INTO usage_daily
        (id, project_id, deployment_id, api_key_id, channel, day, requests, errors, tokens)
    VALUES
        (:id, :project_id, :deployment_id, :api_key_id, :channel, :day, 1, :errors, :tokens)
    ON CONFLICT (project_id, COALESCE(deployment_id, '{_NIL}'::uuid),
                 COALESCE(api_key_id, '{_NIL}'::uuid), channel, day)
    DO UPDATE SET
        requests = usage_daily.requests + 1,
        errors = usage_daily.errors + EXCLUDED.errors,
        tokens = CASE
            WHEN EXCLUDED.tokens IS NULL THEN usage_daily.tokens
            ELSE COALESCE(usage_daily.tokens, 0) + EXCLUDED.tokens
        END
    """  # noqa: S608  (constant interpolation only; all values are bound parameters)
)


def today() -> date:
    """The current UTC day (usage days roll over at 00:00 UTC)."""
    return datetime.now(UTC).date()


async def record_usage(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    deployment_id: uuid.UUID | None,
    api_key_id: uuid.UUID | None,
    channel: str,
    ok: bool,
    tokens: int | None,
) -> None:
    """Atomically count one request (and one error when ``ok`` is false). Does not commit."""
    await session.execute(
        _UPSERT,
        {
            "id": uuid.uuid4(),
            "project_id": project_id,
            "deployment_id": deployment_id,
            "api_key_id": api_key_id,
            "channel": channel,
            "day": today(),
            "errors": 0 if ok else 1,
            "tokens": tokens,
        },
    )


async def get_today(session: AsyncSession, *, deployment_id: uuid.UUID, channel: str) -> int:
    """Requests counted today (UTC) for a deployment and channel, across all keys."""
    total = await session.scalar(
        select(func.coalesce(func.sum(UsageDaily.requests), 0)).where(
            UsageDaily.deployment_id == deployment_id,
            UsageDaily.channel == channel,
            UsageDaily.day == today(),
        )
    )
    return int(total or 0)
