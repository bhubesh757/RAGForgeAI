"""Simple in-memory, per-process sliding-window rate limiter keyed by API key."""

import time
from collections import deque
from collections.abc import Callable, Hashable

from app.core.errors import AppError


class RateLimitedError(AppError):
    """Too many requests for one API key within the window."""

    status_code = 429
    code = "rate_limited"


class SlidingWindowRateLimiter:
    """Allows ``limit`` hits per ``window`` seconds for each key."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Create an empty limiter (``clock`` is injectable for tests)."""
        self._clock = clock
        self._hits: dict[Hashable, deque[float]] = {}

    def hit(self, key: Hashable, *, limit: int, window: float) -> None:
        """Record one request or raise RateLimitedError when the key is over its limit."""
        now = self._clock()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = max(0.0, hits[0] + window - now)
            raise RateLimitedError(
                "Rate limit exceeded for this API key",
                details={"retry_after_seconds": round(retry_after, 3), "limit": limit},
            )
        hits.append(now)

    def reset(self) -> None:
        """Forget every recorded hit."""
        self._hits.clear()


api_key_rate_limiter = SlidingWindowRateLimiter()
"""Process-wide limiter shared by deployment invocations and the MCP endpoint."""
