"""Readiness reports 503 with the error envelope when the database is unreachable."""

from collections.abc import AsyncIterator

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import get_db_session
from app.main import create_app

_UNREACHABLE_DB = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none"


async def test_ready_returns_503_when_database_is_down() -> None:
    engine = create_async_engine(_UNREACHABLE_DB, connect_args={"timeout": 2})
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def broken_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db_session] = broken_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/ready")
        liveness = await client.get("/health")
    await engine.dispose()
    assert liveness.status_code == 200
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "not_ready"
    assert error["details"]["checks"] == {"database": "error", "pgvector": "error"}
