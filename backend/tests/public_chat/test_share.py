"""Share settings (owner), public branding, rotation, kill switch and uniform 404s."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import AuditEvent
from tests.conftest import DrainJobs, RegisterUser
from tests.public_chat.helpers import enable_share, public_url, rag_deployment

pytestmark = pytest.mark.integration


async def test_share_settings_lifecycle(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs, name="Support Bot")
    missing = await client.get(setup.share_url, headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "share_not_configured"
    assert (await client.post(f"{setup.share_url}/rotate", headers=auth_headers)).status_code == 404

    created = await client.put(setup.share_url, json={}, headers=auth_headers)
    assert created.status_code == 200, created.text
    share = created.json()
    assert share["enabled"] is False
    assert share["title"] == "Support Bot"
    assert share["rate_limit_per_min"] == 30
    assert share["daily_message_cap"] == 200
    assert share["usage_today"] == {"messages": 0, "cap": 200}
    assert len(share["public_id"]) >= 22
    assert set(share) == {
        "deployment_id",
        "public_id",
        "enabled",
        "title",
        "welcome_message",
        "starter_questions",
        "accent_color",
        "rate_limit_per_min",
        "daily_message_cap",
        "usage_today",
        "rotated_at",
        "updated_at",
    }
    # Disabled: the public page does not exist yet.
    assert (await client.get(public_url(share["public_id"]))).status_code == 404

    updated = await enable_share(
        client,
        auth_headers,
        setup,
        title="  Pelican help  ",
        welcome_message="Hi!",
        starter_questions=["Where do pelicans nest?"],
        accent_color="#FF8800",
        rate_limit_per_min=5,
        daily_message_cap=50,
    )
    assert updated["public_id"] == share["public_id"]
    assert updated["title"] == "Pelican help"
    assert updated["accent_color"] == "#ff8800"
    branding = await client.get(public_url(share["public_id"]))
    assert branding.status_code == 200
    assert branding.json() == {
        "title": "Pelican help",
        "welcome_message": "Hi!",
        "starter_questions": ["Where do pelicans nest?"],
        "accent_color": "#ff8800",
    }

    rotated = await client.post(f"{setup.share_url}/rotate", headers=auth_headers)
    assert rotated.status_code == 200
    new_id = rotated.json()["public_id"]
    assert new_id != share["public_id"]
    assert rotated.json()["rotated_at"] is not None
    assert (await client.get(public_url(share["public_id"]))).status_code == 404
    assert (await client.get(public_url(new_id))).status_code == 200

    await client.put(setup.share_url, json={"enabled": False}, headers=auth_headers)
    assert (await client.get(public_url(new_id))).status_code == 404

    async with session_factory() as session:
        actions = list(
            await session.scalars(select(AuditEvent.action).order_by(AuditEvent.created_at))
        )
    for action in ("deployment.created", "share.enabled", "share.rotated", "share.disabled"):
        assert action in actions


@pytest.mark.parametrize(
    "body",
    [
        {"title": ""},
        {"title": "x" * 81},
        {"welcome_message": "x" * 501},
        {"starter_questions": ["a", "b", "c", "d", "e"]},
        {"starter_questions": ["x" * 121]},
        {"starter_questions": ["  "]},
        {"accent_color": "red"},
        {"rate_limit_per_min": 0},
        {"rate_limit_per_min": 61},
        {"daily_message_cap": 2001},
        {"public_id": "mine"},
    ],
)
async def test_share_validation(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    body: dict[str, object],
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs)
    response = await client.put(setup.share_url, json=body, headers=auth_headers)
    assert response.status_code == 422, body


async def test_uniform_not_found(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs)
    share = await enable_share(client, auth_headers, setup)
    unknown = await client.get(public_url("does-not-exist"))
    await client.patch(
        f"/api/v1/projects/{setup.project_id}/deployments/{setup.deployment['id']}",
        json={"status": "paused"},
        headers=auth_headers,
    )
    paused = await client.get(public_url(share["public_id"]))
    paused_post = await client.post(
        f"{public_url(share['public_id'])}/messages", json={"message": "hi"}
    )
    for response in (unknown, paused, paused_post):
        assert response.status_code == 404
        error = response.json()["error"]
        assert (error["code"], error["message"]) == ("not_found", "Not found")


async def test_owner_routes_are_tenant_scoped(
    client: httpx.AsyncClient, register_user: RegisterUser, drain_jobs: DrainJobs
) -> None:
    alice = await register_user(email="alice-share@example.com")
    bob = await register_user(email="bob-share@example.com")
    setup = await rag_deployment(client, alice, drain_jobs)
    await enable_share(client, alice, setup)
    assert (await client.get(setup.share_url, headers=bob)).status_code == 404
    assert (await client.put(setup.share_url, json={}, headers=bob)).status_code == 404
    assert (await client.post(f"{setup.share_url}/rotate", headers=bob)).status_code == 404
    assert (await client.get(setup.conversations_url, headers=bob)).status_code == 404
