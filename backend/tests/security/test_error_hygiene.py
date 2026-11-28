"""Error responses use the standard envelope, carry a request id and never leak internals."""

import uuid

import httpx
import pytest

from tests.security.conftest import API

pytestmark = pytest.mark.integration

LEAK_MARKERS = ("Traceback", 'File "', "sqlalchemy", "asyncpg", "psycopg", "site-packages")
SUBMITTED_PASSWORD = "Zx9-unique-password-marker"


def _assert_safe_envelope(response: httpx.Response) -> dict[str, object]:
    for marker in LEAK_MARKERS:
        assert marker not in response.text, f"{marker!r} leaked: {response.text[:500]}"
    error: dict[str, object] = response.json()["error"]
    assert isinstance(error["code"], str)
    assert isinstance(error["message"], str)
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error


async def test_unknown_route_uses_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/definitely-not-a-route")
    assert response.status_code == 404
    _assert_safe_envelope(response)


async def test_method_not_allowed_uses_envelope(client: httpx.AsyncClient) -> None:
    response = await client.put(f"{API}/auth/login", json={})
    assert response.status_code == 405
    _assert_safe_envelope(response)


async def test_malformed_json_is_a_clean_422(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/login",
        content=b'{"email": "a@example.com", "password": ',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    error = _assert_safe_envelope(response)
    assert error["code"] == "request_validation_failed"


async def test_validation_errors_do_not_echo_submitted_secrets(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "not-an-email", "password": SUBMITTED_PASSWORD, "display_name": ""},
    )
    assert response.status_code == 422
    error = _assert_safe_envelope(response)
    assert SUBMITTED_PASSWORD not in response.text
    details = error["details"]
    assert isinstance(details, dict)
    for item in details["errors"]:
        assert set(item) <= {"loc", "msg", "type"}, item


async def test_invalid_uuid_path_is_422_not_500(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.get(f"{API}/projects/not-a-uuid", headers=auth_headers)
    assert response.status_code == 422
    _assert_safe_envelope(response)


async def test_missing_resource_is_404_envelope(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.get(f"{API}/projects/{uuid.uuid4()}", headers=auth_headers)
    assert response.status_code == 404
    assert _assert_safe_envelope(response)["code"] == "not_found"


async def test_request_id_generated_and_echoed(client: httpx.AsyncClient) -> None:
    generated = await client.get(f"{API}/health")
    assert generated.headers.get("X-Request-ID")
    echoed = await client.get(f"{API}/health", headers={"X-Request-ID": "trace-abc-123"})
    assert echoed.headers["X-Request-ID"] == "trace-abc-123"


async def test_health_endpoints_are_public_and_minimal(client: httpx.AsyncClient) -> None:
    health = await client.get(f"{API}/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    ready = await client.get(f"{API}/ready")
    assert ready.status_code == 200
    assert set(ready.json()) == {"status", "checks"}
    assert "postgresql" not in ready.text.lower()
