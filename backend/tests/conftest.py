"""Shared pytest fixtures.

Integration tests run against a real PostgreSQL + pgvector database
(``RAGFORGE_TEST_DATABASE_URL``, default: local ``ragforge_test``). The schema is created
once per session with ``alembic upgrade head`` (so migrations are exercised from an empty
database) and all tables are truncated before each test that uses the database.
"""

import os
import shutil
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

_STORAGE_DIR = Path(tempfile.mkdtemp(prefix="ragforge-test-storage-"))
os.environ.setdefault(
    "RAGFORGE_TEST_DATABASE_URL",
    "postgresql+asyncpg://ragforge:ragforge@localhost:5433/ragforge_test",
)
os.environ["RAGFORGE_DATABASE_URL"] = os.environ["RAGFORGE_TEST_DATABASE_URL"]
os.environ["RAGFORGE_ENVIRONMENT"] = "test"
os.environ["RAGFORGE_STORAGE_ROOT"] = str(_STORAGE_DIR)
os.environ["RAGFORGE_DEFAULT_EMBEDDING_PROVIDER"] = "local-hash"
os.environ["RAGFORGE_DEFAULT_LLM_PROVIDER"] = "local-extractive"
os.environ["RAGFORGE_ANTHROPIC_API_KEY"] = ""
os.environ["RAGFORGE_OPENAI_API_KEY"] = ""
os.environ["RAGFORGE_GEMINI_API_KEY"] = ""

import httpx  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_session_factory  # noqa: E402

BACKEND_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Validated test settings."""
    return get_settings()


@pytest.fixture(scope="session")
def migrated_database(settings: Settings) -> str:
    """Run Alembic migrations from scratch against the test database (once per session)."""
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return settings.database_url


@pytest.fixture
async def session_factory(
    migrated_database: str,
) -> async_sessionmaker[AsyncSession]:
    """Session factory on a freshly truncated database."""
    engine = get_engine()
    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    return get_session_factory()


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """A session for direct service-level tests (caller commits as needed)."""
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client bound to the ASGI app (no network)."""
    from app.main import create_app

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


RegisterUser = Callable[..., Awaitable[dict[str, str]]]


@pytest.fixture
def register_user(client: httpx.AsyncClient) -> RegisterUser:
    """Register a user and return bearer auth headers."""

    async def _register(
        email: str = "alice@example.com",
        password: str = "correct-horse-battery",  # noqa: S107  (test-only credential)
    ) -> dict[str, str]:
        response = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "display_name": email.split("@")[0]},
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _register


@pytest.fixture
async def auth_headers(register_user: RegisterUser) -> dict[str, str]:
    """Auth headers for a default test user."""
    return await register_user()


DrainJobs = Callable[[], Awaitable[int]]


@pytest.fixture
def drain_jobs(session_factory: async_sessionmaker[AsyncSession], settings: Settings) -> DrainJobs:
    """Run queued background jobs in-process until the queue is empty; returns jobs run."""
    from app.jobs.worker import run_pending_jobs

    async def _drain() -> int:
        return await run_pending_jobs(session_factory, settings)

    return _drain


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Remove the temporary storage directory."""
    shutil.rmtree(_STORAGE_DIR, ignore_errors=True)
