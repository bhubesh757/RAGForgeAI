"""In-memory, per-process sliding-window rate limiter (API keys, public chat)."""

import math
import time
from collections import deque
from collections.abc import Callable, Hashable
from typing import Any

from app.core.errors import AppError

_PRUNE_THRESHOLD = 10_000


class RateLimitedError(AppError):
    """Too many requests within the window (or the daily cap was reached)."""

    status_code = 429
    code = "rate_limited"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Create the error; ``headers`` (Retry-After, X-RateLimit-*) are sent when supported."""
        super().__init__(message, details=details)
        self.headers = headers or {}
        if "retry_after_seconds" in (details or {}) and "Retry-After" not in self.headers:
            seconds = max(1, math.ceil(float((details or {})["retry_after_seconds"])))
            self.headers["Retry-After"] = str(seconds)


class DailyCapReachedError(RateLimitedError):
    """The per-share daily message cap was reached."""

    code = "daily_cap_reached"


class SlidingWindowRateLimiter:
    """Allows ``limit`` hits per ``window`` seconds for each key."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Create an empty limiter (``clock`` is injectable for tests)."""
        self._clock = clock
        self._hits: dict[Hashable, deque[float]] = {}

    def _prune(self, now: float, window: float) -> None:
        if len(self._hits) < _PRUNE_THRESHOLD:
            return
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= now - window]:
            del self._hits[key]

    def hit(
        self,
        key: Hashable,
        *,
        limit: int,
        window: float,
        message: str = "Rate limit exceeded for this API key",
    ) -> int:
        """Record one request; return the remaining allowance or raise RateLimitedError."""
        now = self._clock()
        self._prune(now, window)
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = max(0.0, hits[0] + window - now)
            raise RateLimitedError(
                message,
                details={"retry_after_seconds": round(retry_after, 3), "limit": limit},
                headers={"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": "0"},
            )
        hits.append(now)
        return limit - len(hits)

    def reset(self) -> None:
        """Forget every recorded hit."""
        self._hits.clear()


api_key_rate_limiter = SlidingWindowRateLimiter()
"""Process-wide limiter shared by deployment invocations and the MCP endpoint."""

public_chat_rate_limiter = SlidingWindowRateLimiter()
"""Process-wide limiter for unauthenticated public chat (per IP, per share, global)."""
