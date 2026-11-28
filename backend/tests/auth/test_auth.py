"""Registration, login, current user and token handling."""

import httpx
import pytest

from tests.api.helpers import API

pytestmark = pytest.mark.integration

PASSWORD = "correct-horse-battery"


async def test_register_login_me(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "  Bob@Example.COM ", "password": PASSWORD, "display_name": " Bob "},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "bob@example.com"
    assert body["user"]["display_name"] == "Bob"
    assert "password" not in response.text
    assert "password_hash" not in response.text

    login = await client.post(
        f"{API}/auth/login", json={"email": "BOB@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["id"] == body["user"]["id"]
    assert me.json()["organization_id"] == body["user"]["organization_id"]


async def test_duplicate_email_conflicts(client: httpx.AsyncClient) -> None:
    payload = {"email": "dup@example.com", "password": PASSWORD, "display_name": "D"}
    assert (await client.post(f"{API}/auth/register", json=payload)).status_code == 201
    payload["email"] = "DUP@example.com"
    response = await client.post(f"{API}/auth/register", json=payload)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


async def test_password_policy(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "s@example.com", "password": "short", "display_name": "S"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_bad_login_is_uniform(client: httpx.AsyncClient, register_user) -> None:
    await register_user("known@example.com", PASSWORD)
    wrong_password = await client.post(
        f"{API}/auth/login", json={"email": "known@example.com", "password": "nope-nope-nope"}
    )
    unknown_user = await client.post(
        f"{API}/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"}
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_user.json()["error"]["message"]


@pytest.mark.parametrize(
    "header", ["Bearer not-a-jwt", "Bearer eyJhbGciOiJIUzI1NiJ9.e30.invalidsig", "Basic abc"]
)
async def test_bad_tokens_rejected(client: httpx.AsyncClient, header: str) -> None:
    response = await client.get(f"{API}/auth/me", headers={"Authorization": header})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_invalid_email_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "not-an-email", "password": PASSWORD, "display_name": "X"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"
