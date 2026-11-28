"""Health/readiness probes and app-level error envelope on the real app."""

import httpx
import pytest

from tests.api.helpers import API

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("prefix", ["", API])
async def test_health_and_ready(client: httpx.AsyncClient, prefix: str) -> None:
    health = await client.get(f"{prefix}/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert health.headers["X-Request-ID"]
    ready = await client.get(f"{prefix}/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "checks": {"database": "ok", "pgvector": "ok"}}


async def test_unauthenticated_request_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/projects", headers={"X-Request-ID": "req-1"})
    assert response.status_code == 401
    assert response.headers["X-Request-ID"] == "req-1"
    assert response.json()["error"] == {
        "code": "unauthenticated",
        "message": "Missing bearer token",
        "request_id": "req-1",
    }


async def test_unknown_route_and_bad_uuid(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    missing = await client.get(f"{API}/does-not-exist", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    bad = await client.get(f"{API}/projects/not-a-uuid", headers=auth_headers)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "request_validation_failed"


async def test_cors_allows_configured_origin_only(client: httpx.AsyncClient) -> None:
    allowed = await client.options(
        f"{API}/projects",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    denied = await client.options(
        f"{API}/projects",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in denied.headers


async def test_openapi_is_published(client: httpx.AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert f"{API}/projects/{{project_id}}/flows/{{flow_id}}/runs" in paths
