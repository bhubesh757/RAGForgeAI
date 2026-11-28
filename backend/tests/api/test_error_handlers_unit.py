"""Error envelope + request-id behavior on a minimal app (no database)."""

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from app.api.errors import register_exception_handlers
from app.core.errors import ConflictError
from app.observability.middleware import RequestIdMiddleware


class _Body(BaseModel):
    count: int


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)

    @app.get("/conflict")
    async def conflict() -> None:
        raise ConflictError("already exists", details={"field": "name"})

    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("database password=hunter2 leaked")

    @app.post("/body")
    async def body(payload: _Body) -> _Body:
        return payload

    return app


def _client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=_app(), raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://t")


async def test_app_error_envelope_and_echoed_request_id() -> None:
    async with _client() as client:
        response = await client.get("/conflict", headers={"X-Request-ID": "abc-123"})
    assert response.status_code == 409
    assert response.headers["X-Request-ID"] == "abc-123"
    assert response.json() == {
        "error": {
            "code": "conflict",
            "message": "already exists",
            "details": {"field": "name"},
            "request_id": "abc-123",
        }
    }


async def test_request_validation_envelope() -> None:
    async with _client() as client:
        response = await client.post("/body", json={"count": "many"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "request_validation_failed"
    assert error["details"]["errors"][0]["loc"] == ["body", "count"]
    assert error["request_id"] == response.headers["X-Request-ID"]


async def test_not_found_route_uses_envelope() -> None:
    async with _client() as client:
        response = await client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_unexpected_error_hides_details() -> None:
    async with _client() as client:
        response = await client.get("/crash", headers={"X-Request-ID": "bad id with spaces"})
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    generated = response.headers["X-Request-ID"]
    assert generated != "bad id with spaces"
    assert body["error"]["request_id"] == generated
