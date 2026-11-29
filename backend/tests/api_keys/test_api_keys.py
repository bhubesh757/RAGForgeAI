"""API key lifecycle, hashing at rest and API-key authentication rules."""

import hashlib

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import bearer, create_api_key, create_deployment, create_versioned_flow
from tests.conftest import RegisterUser

pytestmark = pytest.mark.integration


async def test_create_list_revoke_and_hash_at_rest(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    key, token = await create_api_key(client, auth_headers, pid, name="CI key")
    assert token.startswith("rfk_")
    assert len(token) >= 4 + 32
    assert key["prefix"] == token[:10]
    assert key["scopes"] == ["invoke", "mcp"]
    assert key["revoked_at"] is None
    assert key["last_used_at"] is None
    assert "token" not in key

    row = await db_session.scalar(select(ApiKey).where(ApiKey.id == key["id"]))
    assert row is not None
    assert row.key_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in (row.key_hash, row.prefix, row.name)

    listing = await client.get(f"{API}/projects/{pid}/api-keys", headers=auth_headers)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["items"]] == [key["id"]]
    assert token not in listing.text

    revoke = await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=auth_headers)
    assert revoke.status_code == 204
    again = await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=auth_headers)
    assert again.status_code == 204
    listing = await client.get(f"{API}/projects/{pid}/api-keys", headers=auth_headers)
    assert listing.json()["items"][0]["revoked_at"] is not None


async def test_tokens_are_unique(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    pid = await create_project(client, auth_headers)
    tokens = {(await create_api_key(client, auth_headers, pid))[1] for _ in range(5)}
    assert len(tokens) == 5


async def test_create_validation(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    pid = await create_project(client, auth_headers)
    url = f"{API}/projects/{pid}/api-keys"
    assert (await client.post(url, json={"name": ""}, headers=auth_headers)).status_code == 422
    bad_scope = await client.post(
        url, json={"name": "k", "scopes": ["admin"]}, headers=auth_headers
    )
    assert bad_scope.status_code == 422
    empty = await client.post(url, json={"name": "k", "scopes": []}, headers=auth_headers)
    assert empty.status_code == 422
    only_mcp = await client.post(url, json={"name": "k", "scopes": ["mcp"]}, headers=auth_headers)
    assert only_mcp.json()["api_key"]["scopes"] == ["mcp"]


async def test_tenant_isolation(client: httpx.AsyncClient, register_user: RegisterUser) -> None:
    alice = await register_user(email="alice-keys@example.com")
    bob = await register_user(email="bob-keys@example.com")
    pid = await create_project(client, alice)
    key, _ = await create_api_key(client, alice, pid)
    assert (await client.get(f"{API}/projects/{pid}/api-keys", headers=bob)).status_code == 404
    assert (
        await client.post(f"{API}/projects/{pid}/api-keys", json={"name": "x"}, headers=bob)
    ).status_code == 404
    assert (
        await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=bob)
    ).status_code == 404
    bob_pid = await create_project(client, bob)
    assert (
        await client.delete(f"{API}/projects/{bob_pid}/api-keys/{key['id']}", headers=bob)
    ).status_code == 404


async def test_key_management_requires_user_auth(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    _, token = await create_api_key(client, auth_headers, pid)
    # An API key is not a user credential.
    response = await client.get(f"{API}/projects/{pid}/api-keys", headers=bearer(token))
    assert response.status_code == 401
    assert (await client.get(f"{API}/projects/{pid}/api-keys")).status_code == 401


async def _deployment(client: httpx.AsyncClient, headers: dict[str, str]) -> tuple[str, str]:
    pid = await create_project(client, headers)
    flow_id, _ = await create_versioned_flow(client, headers, pid)
    deployment = await create_deployment(client, headers, pid, flow_id, slug="keys-test")
    return pid, deployment["slug"]


async def test_api_key_auth_rejections(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    pid, slug = await _deployment(client, auth_headers)
    url = f"{API}/public/deployments/{slug}/invoke"
    body = {"inputs": {"in": "hi"}}

    missing = await client.post(url, json=body)
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "unauthenticated"
    garbage = await client.post(url, json=body, headers=bearer("rfk_not-a-real-key"))
    assert garbage.status_code == 401
    jwt_user = await client.post(url, json=body, headers=auth_headers)
    assert jwt_user.status_code == 401

    key, token = await create_api_key(client, auth_headers, pid, scopes=["mcp"])
    wrong_scope = await client.post(url, json=body, headers=bearer(token))
    assert wrong_scope.status_code == 403
    assert wrong_scope.json()["error"]["code"] == "forbidden"

    other = await register_user(email="other-keys@example.com")
    other_pid = await create_project(client, other)
    _, other_token = await create_api_key(client, other, other_pid)
    wrong_project = await client.post(url, json=body, headers=bearer(other_token))
    assert wrong_project.status_code == 404

    _, good = await create_api_key(client, auth_headers, pid)
    ok = await client.post(url, json=body, headers=bearer(good))
    assert ok.status_code == 200, ok.text
    keys = (await client.get(f"{API}/projects/{pid}/api-keys", headers=auth_headers)).json()
    used = {item["prefix"]: item["last_used_at"] for item in keys["items"]}
    assert used[good[:10]] is not None

    good_id = next(item["id"] for item in keys["items"] if item["prefix"] == good[:10])
    await client.delete(f"{API}/projects/{pid}/api-keys/{good_id}", headers=auth_headers)
    revoked = await client.post(url, json=body, headers=bearer(good))
    assert revoked.status_code == 401
    assert key["id"] != good_id
