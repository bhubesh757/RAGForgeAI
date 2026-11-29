"""Personal LLM keys: owner-only CRUD, default switching, resolution order, playground use."""

import json
import logging
import uuid

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.secrets.credentials import project_settings
from app.secrets.llm_keys import LlmCredentialError
from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs, RegisterUser
from tests.knowledge_bases.helpers import create_kb, upload_ok
from tests.secrets.test_wiring import RAW, RAW2, GeminiMock, issue_codes

pytestmark = pytest.mark.integration

KEYS = f"{API}/me/llm-keys"


async def _add(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    value: str = RAW,
    provider: str = "gemini",
    label: str = "mine",
    **extra: object,
) -> dict[str, object]:
    r = await client.post(
        KEYS,
        json={"provider": provider, "label": label, "api_key": value, **extra},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


async def test_crud_and_value_hygiene(
    client: httpx.AsyncClient, auth_headers: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    created = await _add(client, auth_headers)
    assert set(created) == {
        "id",
        "provider",
        "label",
        "preview",
        "is_default",
        "created_at",
        "updated_at",
        "last_used_at",
    }
    assert created["is_default"] is True  # first key per provider
    assert str(created["preview"]).endswith(RAW[-4:])
    rotated = RAW + "ROTATED"
    patched = await client.patch(
        f"{KEYS}/{created['id']}",
        json={"api_key": rotated, "label": "renamed"},
        headers=auth_headers,
    )
    assert patched.json()["label"] == "renamed"
    listed = await client.get(KEYS, headers=auth_headers)
    for text in (json.dumps(created), patched.text, listed.text, caplog.text):
        assert RAW not in text
        assert rotated not in text
    assert (await client.delete(f"{KEYS}/{created['id']}", headers=auth_headers)).status_code == 204
    assert (await client.get(KEYS, headers=auth_headers)).json() == {"items": []}


async def test_unknown_provider_and_auth(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    for provider in ("local-extractive", "nope"):
        r = await client.post(
            KEYS,
            json={"provider": provider, "label": "x", "api_key": RAW},
            headers=auth_headers,
        )
        assert r.status_code == 422
        assert RAW not in r.text
    assert (await client.get(KEYS)).status_code == 401


async def test_owner_only(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    key = await _add(client, auth_headers)
    other = await register_user("bob@example.com")
    assert (await client.get(KEYS, headers=other)).json() == {"items": []}
    assert (
        await client.patch(f"{KEYS}/{key['id']}", json={"label": "x"}, headers=other)
    ).status_code == 404
    assert (await client.delete(f"{KEYS}/{key['id']}", headers=other)).status_code == 404
    assert len((await client.get(KEYS, headers=auth_headers)).json()["items"]) == 1


async def test_default_switching(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    first = await _add(client, auth_headers, label="a")
    second = await _add(client, auth_headers, RAW2, label="b")
    other_provider = await _add(client, auth_headers, "sk-" + "x" * 20, "openai", "o")
    assert (first["is_default"], second["is_default"], other_provider["is_default"]) == (
        True,
        False,
        True,
    )
    r = await client.patch(
        f"{KEYS}/{second['id']}", json={"is_default": True}, headers=auth_headers
    )
    assert r.json()["is_default"] is True
    items = {
        i["label"]: i["is_default"]
        for i in (await client.get(KEYS, headers=auth_headers)).json()["items"]
    }
    assert items == {"a": False, "b": True, "o": True}
    third = await _add(client, auth_headers, "z" * 20, label="c", is_default=True)
    assert third["is_default"] is True
    items = {
        i["label"]: i["is_default"]
        for i in (await client.get(KEYS, headers=auth_headers)).json()["items"]
    }
    assert items == {"a": False, "b": False, "o": True, "c": True}


async def test_resolution_order(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    register_user: RegisterUser,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    pid = uuid.UUID(await create_project(client, auth_headers))
    server = settings.model_copy(update={"gemini_api_key": SecretStr("server-key")})

    async def key(credential: str | None = None) -> str | None:
        async with session_factory() as session:
            resolved = await project_settings(session, server, pid, "gemini", credential)
            await session.commit()
        return resolved.gemini_api_key.get_secret_value() if resolved.gemini_api_key else None

    assert await key() == "server-key"
    await client.post(
        f"{API}/projects/{pid}/secrets",
        json={"name": "GEMINI_API_KEY", "value": "project-secret-value"},
        headers=auth_headers,
    )
    assert await key() == "project-secret-value"
    personal = await _add(client, auth_headers, RAW)
    assert await key() == RAW  # personal default beats project secret and server
    second = await _add(client, auth_headers, RAW2, label="second")
    assert await key() == RAW
    assert await key(str(second["id"])) == RAW2
    assert await key("GEMINI_API_KEY") == "project-secret-value"

    # wrong provider, unknown id, other organization -> llm_credential_invalid
    openai = await _add(client, auth_headers, "sk-" + "o" * 20, "openai", "o")
    for bad in (str(openai["id"]), str(uuid.uuid4())):
        with pytest.raises(LlmCredentialError) as exc:
            await key(bad)
        assert exc.value.code == "llm_credential_invalid"
    outsider = await register_user("eve@example.com")
    eve_key = await _add(client, outsider, "e" * 20)
    with pytest.raises(LlmCredentialError):
        await key(str(eve_key["id"]))
    # last_used_at recorded
    items = (await client.get(KEYS, headers=auth_headers)).json()["items"]
    assert next(i for i in items if i["id"] == personal["id"])["last_used_at"] is not None


async def test_providers_listing_and_flow_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    base = f"{API}/projects/{pid}/providers"
    gem = next(
        p
        for p in (await client.get(base, headers=auth_headers)).json()["llm"]
        if p["id"] == "gemini"
    )
    assert (gem["configured"], gem["credential_source"], gem["builtin"], gem["personal_keys"]) == (
        False,
        None,
        False,
        [],
    )
    key = await _add(client, auth_headers)
    listing = (await client.get(base, headers=auth_headers)).json()
    gem = next(p for p in listing["llm"] if p["id"] == "gemini")
    assert gem["configured"] is True
    assert gem["credential_source"] == "personal_key"
    assert [(k["id"], k["label"], k["is_default"]) for k in gem["personal_keys"]] == [
        (key["id"], "mine", True)
    ]
    assert RAW not in json.dumps(listing)
    # UUID credentials are accepted in flow JSON and validated
    assert not {"llm_credential_invalid", "llm_provider_unavailable"} & await issue_codes(
        client, auth_headers, pid, {"provider": "gemini", "credential": key["id"]}
    )
    assert "llm_credential_invalid" in await issue_codes(
        client, auth_headers, pid, {"provider": "gemini", "credential": str(uuid.uuid4())}
    )
    assert "llm_credential_invalid" in await issue_codes(
        client, auth_headers, pid, {"provider": "openai", "credential": key["id"]}
    )


async def test_playground_uses_personal_key(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    gemini_mock: GeminiMock,
) -> None:
    pid = await create_project(client, auth_headers)
    default = await _add(client, auth_headers, RAW, label="default")
    chosen = await _add(client, auth_headers, RAW2, label="chosen")
    kb = await create_kb(client, auth_headers, pid)
    await upload_ok(client, auth_headers, pid, kb["id"], "p.txt", b"Refunds take five days.")
    await drain_jobs()
    session = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions", json={}, headers=auth_headers
        )
    ).json()
    url = f"{API}/projects/{pid}/playground/sessions/{session['id']}/messages"
    for config, expected in (
        ({"llm_provider": "gemini"}, RAW),
        ({"llm_provider": "gemini", "credential": chosen["id"]}, RAW2),
    ):
        gemini_mock.keys.clear()
        asked = await client.post(
            url,
            json={"question": "Refund time?", "knowledge_base_id": kb["id"], "config": config},
            headers=auth_headers,
        )
        assert asked.status_code == 202, asked.text
        await drain_jobs()
        assert set(gemini_mock.keys) == {expected}
    messages = (await client.get(url, headers=auth_headers)).json()["items"]
    assert all(m["status"] == "complete" for m in messages)
    assert RAW not in json.dumps(messages)
    assert default["id"] != chosen["id"]
