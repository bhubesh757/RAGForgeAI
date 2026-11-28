"""Exponential retry backoff."""

from app.core.config import Settings
from app.jobs.queue import retry_delay_seconds


def test_backoff_doubles_and_caps(settings: Settings) -> None:
    custom = settings.model_copy(
        update={"job_retry_backoff_base_seconds": 2.0, "job_retry_backoff_max_seconds": 10.0}
    )
    assert [retry_delay_seconds(n, custom) for n in (1, 2, 3, 4, 5)] == [2.0, 4.0, 8.0, 10.0, 10.0]
