"""Secret manager API: CRUD, value hygiene, tenant isolation, provider resolution."""

import json
import logging
import uuid

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ProviderNotConfiguredError
from app.db.models import ProjectSecret
from app.secrets.credentials import (
    credential_source,
    llm_provider_for_project,
    project_settings,
)
from app.secrets.service import SecretNotFoundError, find_secret_value, resolve_secret_value
from tests.api.helpers import API, create_project
from tests.conftest import RegisterUser

pytestmark = pytest.mark.integration

# Built at runtime so the literal never appears in source.
RAW = "AIza" + "SyTestValueNotReal0123456789"


async def _create(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, name: str, value: str = RAW
) -> httpx.Response:
    return await client.post(
        f"{API}/projects/{pid}/secrets",
        json={"name": name, "value": value, "description": "d"},
        headers=headers,
    )


async def test_crud_never_returns_value(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    pid = await create_project(client, auth_headers)
    created = await _create(client, auth_headers, pid, "GEMINI_API_KEY")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "GEMINI_API_KEY"
    assert body["preview"].endswith(RAW[-4:])
    assert set(body) == {
        "id",
        "name",
        "description",
        "preview",
        "created_at",
        "updated_at",
        "last_used_at",
    }
    responses = [created]
    responses.append(await client.get(f"{API}/projects/{pid}/secrets", headers=auth_headers))
    assert [s["name"] for s in responses[-1].json()["items"]] == ["GEMINI_API_KEY"]

    dup = await _create(client, auth_headers, pid, "GEMINI_API_KEY")
    assert dup.status_code == 409
    responses.append(dup)

    new_value = RAW + "ROTATED"
    patched = await client.patch(
        f"{API}/projects/{pid}/secrets/{body['id']}",
        json={"value": new_value, "description": "rotated"},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "rotated"
    responses.append(patched)
    async with session_factory() as session:
        assert await find_secret_value(session, uuid.UUID(pid), "GEMINI_API_KEY") == new_value
        stored = (await session.scalars(select(ProjectSecret))).one()
        assert RAW.encode() not in stored.ciphertext
        assert stored.key_version == 1

    for r in responses:
        assert RAW not in r.text
        assert new_value not in r.text
    assert RAW not in caplog.text
    assert new_value not in caplog.text

    deleted = await client.delete(
        f"{API}/projects/{pid}/secrets/{body['id']}", headers=auth_headers
    )
    assert deleted.status_code == 204
    assert (await client.get(f"{API}/projects/{pid}/secrets", headers=auth_headers)).json() == {
        "items": []
    }
    assert (
        await client.delete(f"{API}/projects/{pid}/secrets/{body['id']}", headers=auth_headers)
    ).status_code == 404


async def test_short_value_has_no_preview(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    r = await _create(client, auth_headers, pid, "SHORT", "tiny")
    assert r.json()["preview"] == ""


@pytest.mark.parametrize("name", ["lower", "1ABC", "HAS-DASH", "A" * 65, "", "WITH SPACE"])
async def test_invalid_names_rejected(
    client: httpx.AsyncClient, auth_headers: dict[str, str], name: str
) -> None:
    pid = await create_project(client, auth_headers)
    r = await _create(client, auth_headers, pid, name)
    assert r.status_code == 422
    assert RAW not in r.text


async def test_validation_error_does_not_echo_value(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    r = await client.post(
        f"{API}/projects/{pid}/secrets",
        json={"name": "bad name", "value": RAW},
        headers=auth_headers,
    )
    assert r.status_code == 422
    assert RAW not in r.text


async def test_tenant_isolation(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    pid = await create_project(client, auth_headers)
    created = (await _create(client, auth_headers, pid, "OPENAI_API_KEY")).json()
    other = await register_user("mallory@example.com")
    base = f"{API}/projects/{pid}/secrets"
    assert (await client.get(base, headers=other)).status_code == 404
    assert (await _create(client, other, pid, "X_KEY")).status_code == 404
    assert (
        await client.patch(f"{base}/{created['id']}", json={"description": "x"}, headers=other)
    ).status_code == 404
    assert (await client.delete(f"{base}/{created['id']}", headers=other)).status_code == 404
    assert (await client.get(f"{API}/projects/{pid}/providers", headers=other)).status_code == 404
    # unauthenticated
    assert (await client.get(base)).status_code == 401
    # still intact
    assert len((await client.get(base, headers=auth_headers)).json()["items"]) == 1


async def test_same_name_allowed_in_different_projects(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    p1 = await create_project(client, auth_headers, "a")
    p2 = await create_project(client, auth_headers, "b")
    assert (await _create(client, auth_headers, p1, "SHARED")).status_code == 201
    assert (await _create(client, auth_headers, p2, "SHARED")).status_code == 201


async def test_resolve_and_find(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    pid = await create_project(client, auth_headers)
    await _create(client, auth_headers, pid, "TOKEN_A")
    async with session_factory() as session:
        assert await resolve_secret_value(session, uuid.UUID(pid), "TOKEN_A") == RAW
        assert await find_secret_value(session, uuid.UUID(pid), "NOPE") is None
        assert await find_secret_value(session, uuid.UUID(pid), "not valid") is None
        with pytest.raises(SecretNotFoundError) as exc:
            await resolve_secret_value(session, uuid.UUID(pid), "NOPE")
        assert exc.value.code == "secret_not_found"
        await session.commit()
    listed = (await client.get(f"{API}/projects/{pid}/secrets", headers=auth_headers)).json()
    assert listed["items"][0]["last_used_at"] is not None


async def test_provider_credential_resolution_order(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    pid = await create_project(client, auth_headers)
    project_id = uuid.UUID(pid)
    server = settings.model_copy(update={"gemini_api_key": SecretStr("server-key")})

    async def key(**kw: str | None) -> str | None:
        async with session_factory() as session:
            resolved = await project_settings(session, server, project_id, "gemini", **kw)
        return resolved.gemini_api_key.get_secret_value() if resolved.gemini_api_key else None

    async def source(**kw: str | None) -> str | None:
        async with session_factory() as session:
            return await credential_source(session, server, project_id, "gemini", **kw)

    assert await key() == "server-key"
    assert await source() == "server"
    await _create(client, auth_headers, pid, "GEMINI_API_KEY", "conventional-key-value")
    assert await key() == "conventional-key-value"
    assert await source() == "project_secret"
    await _create(client, auth_headers, pid, "TEAM_GEMINI", "explicit-key-value-xx")
    assert await key(credential="TEAM_GEMINI") == "explicit-key-value-xx"
    with pytest.raises(SecretNotFoundError):
        await key(credential="MISSING_ONE")
    # non-keyed providers are untouched
    async with session_factory() as session:
        assert await project_settings(session, server, project_id, "local-hash") is server


async def test_providers_endpoint_reflects_project_secret(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    before = (await client.get(f"{API}/projects/{pid}/providers", headers=auth_headers)).json()
    gem = next(p for p in before["llm"] if p["id"] == "gemini")
    assert gem["configured"] is False
    assert gem["credential_source"] is None
    local = next(p for p in before["llm"] if p["id"] == "local-extractive")
    assert local["configured"] is True
    assert local["credential_source"] is None
    await _create(client, auth_headers, pid, "GEMINI_API_KEY")
    after = (await client.get(f"{API}/projects/{pid}/providers", headers=auth_headers)).json()
    for group in ("llm", "embedding"):
        gem = next(p for p in after[group] if p["id"] == "gemini")
        assert gem["configured"] is True
        assert gem["credential_source"] == "project_secret"
    assert RAW not in json.dumps(after)


async def test_llm_provider_for_project_requires_key(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    pid = await create_project(client, auth_headers)
    with pytest.raises(ProviderNotConfiguredError):
        await llm_provider_for_project(session_factory, settings, uuid.UUID(pid), "gemini")
    await _create(client, auth_headers, pid, "GEMINI_API_KEY")
    provider = await llm_provider_for_project(session_factory, settings, uuid.UUID(pid), "gemini")
    assert provider.configured
