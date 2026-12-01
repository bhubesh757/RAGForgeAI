"""Abuse controls for unauthenticated public chat.

Order (cheapest first, so a flood never reaches the database): per-IP window, per-share
window, global ceiling, then the daily cap counted in Postgres (survives restarts).
Fails closed: if the daily count cannot be read the request is refused.
"""

import uuid
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_keys.rate_limit import DailyCapReachedError, public_chat_rate_limiter
from app.core.client_ip import client_ip
from app.core.config import Settings
from app.core.errors import AppError
from app.observability.logging import get_logger
from app.usage import service

CHANNEL_SHARE = "share"
_SECONDS_PER_DAY = 86_400
_logger = get_logger(__name__)


class LimitsUnavailableError(AppError):
    """Limits could not be evaluated, so the request is refused (fail closed)."""

    status_code = 503
    code = "limits_unavailable"


def _seconds_until_utc_midnight() -> int:
    now = datetime.now(UTC)
    return _SECONDS_PER_DAY - (now.hour * 3600 + now.minute * 60 + now.second)


async def enforce_public_chat(
    request: Request,
    session: AsyncSession,
    settings: Settings,
    *,
    share_id: uuid.UUID,
    deployment_id: uuid.UUID,
    rate_limit_per_min: int,
    daily_message_cap: int,
) -> None:
    """Raise RateLimitedError (``rate_limited`` | ``daily_cap_reached``) when over a limit."""
    window = settings.rate_limit_window_seconds
    ip = client_ip(request, settings)
    public_chat_rate_limiter.hit(
        ("chat-ip", ip),
        limit=settings.public_chat_ip_rate_per_min,
        window=window,
        message="Too many messages from your network. Please slow down.",
    )
    share_limit = max(1, min(rate_limit_per_min, settings.public_chat_max_rate_per_min))
    public_chat_rate_limiter.hit(
        ("chat-share", share_id),
        limit=share_limit,
        window=window,
        message="This chat is busy right now. Please try again shortly.",
    )
    public_chat_rate_limiter.hit(
        ("chat-global",),
        limit=settings.public_chat_global_rate_per_min,
        window=window,
        message="This chat is busy right now. Please try again shortly.",
    )
    cap = max(1, min(daily_message_cap, settings.public_chat_max_daily_cap))
    try:
        used = await service.get_today(session, deployment_id=deployment_id, channel=CHANNEL_SHARE)
    except SQLAlchemyError:
        _logger.warning("public_chat_limits_unavailable", deployment_id=str(deployment_id))
        raise LimitsUnavailableError("Chat is temporarily unavailable") from None
    if used >= cap:
        retry = _seconds_until_utc_midnight()
        raise DailyCapReachedError(
            "This chat has reached its daily message limit. Please come back tomorrow.",
            details={"retry_after_seconds": retry, "limit": cap},
            headers={"Retry-After": str(retry)},
        )
