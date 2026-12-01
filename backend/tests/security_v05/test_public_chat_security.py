"""Security checks against the public chat routes (run once the routes are mounted)."""

from typing import Any

import httpx
import pytest

from app.api_keys import rate_limit
from app.core.config import Settings
from app.main import create_app
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import create_deployment, create_versioned_flow


def _mounted() -> bool:
    return any(
        path.endswith("/public/chat/{public_id}/messages")
        for path in create_app().openapi()["paths"]
    )


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _mounted(), reason="public chat routes are not mounted yet"),
]


async def _share(client: httpx.AsyncClient, headers: dict[str, str]) -> tuple[str, str, str]:
    pid = await create_project(client, headers)
    flow_id, _ = await create_versioned_flow(client, headers, pid)
    deployment = await create_deployment(client, headers, pid, flow_id, slug="chat-sec")
    base = f"{API}/projects/{pid}/deployments/{deployment['id']}"
    put = await client.put(f"{base}/share", json={"enabled": True}, headers=headers)
    assert put.status_code == 200, put.text
    return pid, base, put.json()["public_id"]


def _strip(body: dict[str, Any]) -> dict[str, Any]:
    body["error"].pop("request_id", None)
    return body


async def test_unknown_disabled_and_rotated_ids_are_indistinguishable(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, base, public_id = await _share(client, auth_headers)
    unknown = await client.get(f"{API}/public/chat/{'z' * 22}")
    await client.put(f"{base}/share", json={"enabled": False}, headers=auth_headers)
    disabled = await client.get(f"{API}/public/chat/{public_id}")
    await client.put(f"{base}/share", json={"enabled": True}, headers=auth_headers)
    rotated = (await client.post(f"{base}/share/rotate", headers=auth_headers)).json()
    old = await client.get(f"{API}/public/chat/{public_id}")
    assert rotated["public_id"] != public_id
    assert (await client.get(f"{API}/public/chat/{rotated['public_id']}")).status_code == 200
    for response in (unknown, disabled, old):
        assert response.status_code == 404
    assert _strip(unknown.json()) == _strip(disabled.json()) == _strip(old.json())


async def test_forged_forwarded_for_cannot_evade_the_ip_limit(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    rate_limit.public_chat_rate_limiter.reset()
    _, _, public_id = await _share(client, auth_headers)
    codes = []
    for index in range(settings.public_chat_ip_rate_per_min + 3):
        response = await client.post(
            f"{API}/public/chat/{public_id}/messages",
            json={"message": "hello"},
            headers={"X-Forwarded-For": f"203.0.113.{index}"},
        )
        codes.append(response.status_code)
    assert codes[-1] == 429
    assert 429 not in codes[: settings.public_chat_ip_rate_per_min]
    rate_limit.public_chat_rate_limiter.reset()


async def test_public_answers_never_contain_traces_prompts_paths_or_secrets(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    rate_limit.public_chat_rate_limiter.reset()
    _, _, public_id = await _share(client, auth_headers)
    response = await client.post(f"{API}/public/chat/{public_id}/messages", json={"message": "hi"})
    text = response.text.lower()
    storage_path = "/" + "tmp/"
    for forbidden in (
        "traceback",
        "node_runs",
        storage_path,
        "system_prompt",
        "authorization",
        "rfk_",
    ):
        assert forbidden not in text
    too_long = await client.post(
        f"{API}/public/chat/{public_id}/messages", json={"message": "x" * 2001}
    )
    assert too_long.status_code == 422
    rate_limit.public_chat_rate_limiter.reset()
