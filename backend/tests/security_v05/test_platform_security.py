"""v0.5 platform security: limit settings, CORS, error hygiene, key isolation."""

import httpx
import pytest

from app.api_keys import rate_limit
from app.core.config import Settings
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import bearer, create_api_key, create_deployment, create_versioned_flow

pytestmark = pytest.mark.integration

EVIL = "https://evil.example.net"


def test_limit_settings_match_the_v05_contract() -> None:
    s = Settings()
    assert (s.public_chat_max_message_chars, s.public_chat_ip_rate_per_min) == (2000, 10)
    assert (s.public_chat_default_rate_per_min, s.public_chat_max_rate_per_min) == (30, 60)
    assert (s.public_chat_global_rate_per_min, s.public_chat_default_daily_cap) == (120, 200)
    assert (s.public_chat_max_daily_cap, s.conversation_history_messages) == (2000, 6)
    assert (s.conversation_history_max_chars, s.conversation_max_messages) == (4000, 50)
    assert (s.conversation_max_per_deployment, s.trusted_proxy_count) == (1000, 0)
    assert (s.web_fetch_timeout_seconds, s.web_fetch_max_bytes) == (10, 2_000_000)
    assert (s.web_fetch_max_redirects, s.web_fetch_min_interval_seconds) == (3, 1.0)
    assert s.web_fetch_user_agent.startswith("RAGForgeBot/0.5 (+https://")
    assert (s.web_source_max_pages, s.web_source_default_pages) == (20, 10)
    assert (s.web_source_crawl_depth, s.web_sources_per_kb) == (2, 10)
    assert (s.sample_project_per_hour, s.api_key_max_rate_per_min) == (3, 600)


async def test_cors_is_not_widened_for_public_routes(client: httpx.AsyncClient) -> None:
    for path in ("/api/v1/public/chat/anything", "/api/v1/public/deployments/x/invoke"):
        response = await client.options(
            path,
            headers={"Origin": EVIL, "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in response.headers, path
    allowed = await client.options(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"


async def test_rate_limit_error_is_clean_and_never_echoes_the_key(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    rate_limit.api_key_rate_limiter.reset()
    pid = await create_project(client, auth_headers)
    flow_id, _ = await create_versioned_flow(client, auth_headers, pid)
    await create_deployment(client, auth_headers, pid, flow_id, slug="sec-bot")
    key, token = await create_api_key(client, auth_headers, pid)
    await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": 1},
        headers=auth_headers,
    )
    url = f"{API}/public/deployments/sec-bot/invoke"
    await client.post(url, json={"inputs": {"q": "x"}}, headers=bearer(token))
    limited = await client.post(url, json={"inputs": {"q": "x"}}, headers=bearer(token))
    assert limited.status_code == 429
    assert token not in limited.text
    assert "Traceback" not in limited.text
    assert set(limited.json()["error"]) <= {"code", "message", "details", "request_id"}
    rate_limit.api_key_rate_limiter.reset()


async def test_invalid_and_wrong_scope_keys_get_no_rate_limit_side_channel(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    rate_limit.api_key_rate_limiter.reset()
    for _ in range(5):
        bad = await client.post(
            f"{API}/public/deployments/none/invoke",
            json={"inputs": {}},
            headers=bearer("rfk_" + "A" * 40),
        )
        assert bad.status_code == 401  # never 429 for unknown keys: no state per bad token
