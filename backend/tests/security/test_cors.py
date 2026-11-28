"""CORS is an explicit allowlist: configured origins are allowed, others are never reflected."""

import httpx
import pytest

from app.core.config import Settings
from tests.security.conftest import API

pytestmark = pytest.mark.integration

EVIL_ORIGIN = "https://evil.example.com"
ACAO = "access-control-allow-origin"


def _preflight_headers(origin: str) -> dict[str, str]:
    return {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }


async def test_preflight_from_unknown_origin_not_allowed(client: httpx.AsyncClient) -> None:
    response = await client.options(f"{API}/projects", headers=_preflight_headers(EVIL_ORIGIN))
    assert response.headers.get(ACAO) not in {EVIL_ORIGIN, "*"}


async def test_simple_request_from_unknown_origin_not_reflected(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(f"{API}/health", headers={"Origin": EVIL_ORIGIN})
    assert response.headers.get(ACAO) not in {EVIL_ORIGIN, "*"}


async def test_null_origin_not_allowed(client: httpx.AsyncClient) -> None:
    response = await client.options(f"{API}/projects", headers=_preflight_headers("null"))
    assert response.headers.get(ACAO) not in {"null", "*"}


async def test_configured_origin_allowed(client: httpx.AsyncClient, settings: Settings) -> None:
    origin = settings.cors_origins[0]
    response = await client.options(f"{API}/projects", headers=_preflight_headers(origin))
    assert response.status_code == 200, response.text
    assert response.headers.get(ACAO) == origin
