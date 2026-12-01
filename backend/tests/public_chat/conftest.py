"""Reset the in-memory public chat limiter between tests."""

from collections.abc import Iterator

import pytest

from app.api_keys.rate_limit import api_key_rate_limiter, public_chat_rate_limiter


@pytest.fixture(autouse=True)
def _reset_limiters() -> Iterator[None]:
    public_chat_rate_limiter.reset()
    api_key_rate_limiter.reset()
    yield
    public_chat_rate_limiter.reset()
    api_key_rate_limiter.reset()
