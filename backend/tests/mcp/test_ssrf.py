"""SSRF guard for outbound MCP connections."""

import pytest

from app.core.config import Settings
from app.mcp import ssrf
from app.mcp.ssrf import McpUrlNotAllowedError, check_url_allowed


@pytest.fixture
def strict(settings: Settings) -> Settings:
    """Production-like settings: private networks are not allowed."""
    return settings.model_copy(update={"mcp_allow_private_networks": False})


def _resolve_to(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
    async def _fake(host: str, port: int) -> list[str]:
        return list(addresses)

    monkeypatch.setattr(ssrf, "resolve_host", _fake)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/mcp",
        "file:///etc/passwd",
        "gopher://example.com",
        "http://",
        "http://user:pass@example.com/mcp",
        "http://example.com:99999/mcp",
    ],
)
async def test_rejects_bad_urls(settings: Settings, url: str) -> None:
    with pytest.raises(McpUrlNotAllowedError):
        await check_url_allowed(url, settings)


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://[fd00:ec2::254]/",
        "http://metadata.google.internal/computeMetadata/v1",
        "http://[::ffff:169.254.169.254]/",
    ],
)
async def test_metadata_always_blocked(settings: Settings, url: str) -> None:
    assert settings.mcp_allow_private_networks is True
    with pytest.raises(McpUrlNotAllowedError, match="metadata"):
        await check_url_allowed(url, settings)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/mcp",
        "http://10.0.0.5/mcp",
        "http://192.168.1.10/mcp",
        "http://172.16.0.1/mcp",
        "http://[::1]/mcp",
        "http://[fe80::1]/mcp",
        "http://169.254.10.10/mcp",
        "http://0.0.0.0/mcp",
        "http://[::ffff:127.0.0.1]/mcp",
        "http://100.64.0.1/mcp",
    ],
)
async def test_private_literals_blocked_when_strict(strict: Settings, url: str) -> None:
    with pytest.raises(McpUrlNotAllowedError, match="private"):
        await check_url_allowed(url, strict)


async def test_private_allowed_in_development(settings: Settings) -> None:
    await check_url_allowed("http://127.0.0.1:8000/mcp", settings)
    await check_url_allowed("http://localhost:8000/mcp", settings)


async def test_hostnames_are_resolved_when_strict(
    strict: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _resolve_to(monkeypatch, "93.184.216.34")
    await check_url_allowed("https://mcp.example.com/mcp", strict)

    _resolve_to(monkeypatch, "93.184.216.34", "10.1.2.3")
    with pytest.raises(McpUrlNotAllowedError, match="private"):
        await check_url_allowed("https://rebind.example.com/mcp", strict)

    _resolve_to(monkeypatch, "fe80::1%en0")
    with pytest.raises(McpUrlNotAllowedError):
        await check_url_allowed("https://scoped.example.com/mcp", strict)

    _resolve_to(monkeypatch)
    with pytest.raises(McpUrlNotAllowedError, match="resolved"):
        await check_url_allowed("https://empty.example.com/mcp", strict)

    async def _fail(host: str, port: int) -> list[str]:
        raise OSError("nxdomain")

    monkeypatch.setattr(ssrf, "resolve_host", _fail)
    with pytest.raises(McpUrlNotAllowedError, match="resolved"):
        await check_url_allowed("https://nx.example.com/mcp", strict)


async def test_public_literal_allowed_when_strict(strict: Settings) -> None:
    await check_url_allowed("https://8.8.8.8/mcp", strict)


def test_production_default_disallows_private_networks() -> None:
    production = Settings(environment="production", jwt_secret="x" * 40)
    assert production.mcp_allow_private_networks is False
    development = Settings(environment="development")
    assert development.mcp_allow_private_networks is True
    explicit = Settings(
        environment="production", jwt_secret="x" * 40, mcp_allow_private_networks=True
    )
    assert explicit.mcp_allow_private_networks is True
