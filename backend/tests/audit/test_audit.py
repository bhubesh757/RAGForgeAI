"""Append-only audit log: events for keys/secrets, secret-free metadata, tenant isolation."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import ALLOWED_METADATA_KEYS, record_audit, sanitize_metadata
from app.db.models import AuditEvent
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import create_api_key
from tests.conftest import RegisterUser

pytestmark = pytest.mark.integration

SECRET_VALUE = "sk-live-SUPER-SECRET-VALUE-123456"


async def _events(client: httpx.AsyncClient, headers: dict[str, str], pid: str) -> list[dict]:  # type: ignore[type-arg]
    response = await client.get(f"{API}/projects/{pid}/audit-events", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]  # type: ignore[no-any-return]


async def test_key_and_secret_actions_are_recorded_without_secret_material(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    key, token = await create_api_key(client, auth_headers, pid, name="CI key")
    created = await client.post(
        f"{API}/projects/{pid}/secrets",
        json={"name": "OPENAI_KEY", "value": SECRET_VALUE},
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text
    secret_id = created.json()["id"]
    await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=auth_headers)
    await client.delete(f"{API}/projects/{pid}/secrets/{secret_id}", headers=auth_headers)

    events = await _events(client, auth_headers, pid)
    assert {e["action"] for e in events} == {
        "api_key.created",
        "api_key.revoked",
        "secret.created",
        "secret.deleted",
    }
    assert all(e["actor_email"] == "alice@example.com" for e in events)
    by_action = {e["action"]: e for e in events}
    assert by_action["secret.created"]["target_id"] == secret_id
    assert by_action["secret.created"]["metadata"] == {"name": "OPENAI_KEY"}
    assert by_action["api_key.created"]["metadata"]["name"] == "CI key"
    blob = str(events) + str(
        [r.event_metadata for r in await db_session.scalars(select(AuditEvent))]
    )
    assert SECRET_VALUE not in blob
    assert token not in blob  # the full API token never reaches the log
    # Revoking twice is idempotent and logs once.
    await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=auth_headers)
    again = await _events(client, auth_headers, pid)
    assert [e["action"] for e in again].count("api_key.revoked") == 1


def test_sanitize_metadata_is_an_allow_list() -> None:
    cleaned = sanitize_metadata(
        {
            "name": "x" * 500,
            "scopes": ["invoke", {"nested": "obj"}, "mcp"],
            "value": SECRET_VALUE,
            "password": "hunter2",
            "api_key": "rfk_secret",
            "token": "t",
            "enabled": True,
        }
    )
    assert set(cleaned) <= ALLOWED_METADATA_KEYS
    assert set(cleaned) == {"name", "scopes", "enabled"}
    assert len(cleaned["name"]) == 200
    assert cleaned["scopes"] == ["invoke", "mcp"]
    assert sanitize_metadata(None) == {}


async def test_record_audit_truncates_and_links_actor(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid = await create_project(client, auth_headers)
    import uuid

    await record_audit(
        db_session,
        actor_user_id=None,
        project_id=uuid.UUID(pid),
        action="share.rotated",
        target_type="deployment",
        target_id="x" * 100,
        metadata={"slug": "bot", "secret": SECRET_VALUE},
    )
    await db_session.commit()
    row = await db_session.scalar(select(AuditEvent).where(AuditEvent.action == "share.rotated"))
    assert row is not None
    assert row.target_id is not None
    assert len(row.target_id) == 64
    assert row.event_metadata == {"slug": "bot"}
    events = await _events(client, auth_headers, pid)
    assert events[0]["actor_email"] is None


async def test_audit_is_tenant_scoped_paginated_and_read_only(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    pid = await create_project(client, auth_headers)
    for index in range(3):
        await create_api_key(client, auth_headers, pid, name=f"k{index}")
    page = await client.get(f"{API}/projects/{pid}/audit-events?limit=2", headers=auth_headers)
    items = page.json()["items"]
    assert len(items) == 2
    older = await client.get(
        f"{API}/projects/{pid}/audit-events",
        params={"before": items[-1]["created_at"], "limit": 10},
        headers=auth_headers,
    )
    assert len(older.json()["items"]) <= 1

    other = await register_user("mallory@example.com")
    assert (
        await client.get(f"{API}/projects/{pid}/audit-events", headers=other)
    ).status_code == 404
    assert (await client.get(f"{API}/projects/{pid}/audit-events")).status_code == 401
    # No write or delete surface exists.
    for method in ("post", "put", "patch", "delete"):
        response = await getattr(client, method)(
            f"{API}/projects/{pid}/audit-events", headers=auth_headers
        )
        assert response.status_code == 405, method
    assert (
        await client.delete(
            f"{API}/projects/{pid}/audit-events/{items[0]['id']}", headers=auth_headers
        )
    ).status_code in (404, 405)
