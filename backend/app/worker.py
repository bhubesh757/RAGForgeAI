"""Worker process entrypoint: ``python -m app.worker`` (graceful on SIGINT/SIGTERM)."""

import asyncio
import signal

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.jobs.worker import run_worker
from app.observability.logging import configure_logging


async def main() -> None:
    """Run the job worker until a termination signal arrives."""
    settings = get_settings()
    configure_logging(settings)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop_event.set)
    try:
        await run_worker(get_session_factory(), settings, stop_event)
    finally:
        await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
