"""SSRF table for the shared outbound-URL guard and client-IP resolution."""

import pytest
from starlette.requests import Request

from app.core import net_guard
from app.core.client_ip import client_ip
from app.core.config import Settings
from app.core.net_guard import UrlNotAllowedError, check_url_allowed, validate_url

PUBLIC = "93.184.216.34"


async def _public(_host: str, _port: int) -> list[str]:
    return [PUBLIC]


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://127.1.2.3:80/",
        "http://10.0.0.5/",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://169.254.170.2/",
        "http://100.100.100.200/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[fd00:ec2::254]/",
        "http://[fe80::1]/",
        "http://0.0.0.0/",
        "http://localhost/",
        "http://metadata.google.internal/",
        "http://2130706433/",  # decimal 127.0.0.1
        "http://0x7f000001/",  # hex 127.0.0.1
        "http://0177.0.0.1/",  # octal 127.0.0.1
        "http://127.1/",  # short form
    ],
)
async def test_private_and_internal_targets_are_refused(url: str, settings: Settings) -> None:
    with pytest.raises(UrlNotAllowedError) as info:
        await check_url_allowed(url, settings)
    assert info.value.status_code == 400
    assert info.value.code == "url_not_allowed"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/",
        "file:///etc/passwd",
        "gopher://example.com/",
        "javascript:alert(1)",
        "http://user:pw@example.com/",
        "http:///nohost",
        "http://example.com:99999/",
        "not a url",
    ],
)
async def test_bad_schemes_credentials_and_malformed_urls(url: str, settings: Settings) -> None:
    with pytest.raises(UrlNotAllowedError):
        await validate_url(url, resolver=_public)


async def test_dns_resolving_to_private_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(_host: str, _port: int) -> list[str]:
        return [PUBLIC, "10.1.2.3"]  # one bad address among good ones is enough

    monkeypatch.setattr(net_guard, "resolve_host", fake)
    with pytest.raises(UrlNotAllowedError, match="private"):
        await validate_url("https://rebind.example.com/")


async def test_unresolvable_and_empty_resolution_fail_closed() -> None:
    async def fail(_h: str, _p: int) -> list[str]:
        raise OSError("nope")

    async def empty(_h: str, _p: int) -> list[str]:
        return []

    for resolver in (fail, empty):
        with pytest.raises(UrlNotAllowedError, match="resolved"):
            await validate_url("https://x.example.com/", resolver=resolver)


async def test_public_host_returns_pinnable_addresses() -> None:
    result = await validate_url("https://docs.example.com/a", resolver=_public)
    assert (result.scheme, result.host, result.port, result.addresses) == (
        "https",
        "docs.example.com",
        443,
        (PUBLIC,),
    )


async def test_allowed_ports_option() -> None:
    ports = frozenset({80, 443})
    await validate_url("http://example.com/", resolver=_public, allowed_ports=ports)
    with pytest.raises(UrlNotAllowedError, match="port"):
        await validate_url("http://example.com:8080/", resolver=_public, allowed_ports=ports)


async def test_check_url_allowed_never_allows_private_even_in_dev(settings: Settings) -> None:
    dev = settings.model_copy(update={"mcp_allow_private_networks": True})
    with pytest.raises(UrlNotAllowedError):
        await check_url_allowed("http://127.0.0.1/", dev)


def _request(peer: str, xff: str | None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request(
        {"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"}
    )


def test_client_ip_ignores_forwarded_header_without_trusted_proxy(settings: Settings) -> None:
    s = settings.model_copy(update={"trusted_proxy_count": 0})
    assert client_ip(_request("9.9.9.9", "1.1.1.1"), s) == "9.9.9.9"


def test_client_ip_uses_nth_entry_from_the_right(settings: Settings) -> None:
    one = settings.model_copy(update={"trusted_proxy_count": 1})
    # The attacker prepends 6.6.6.6; the trusted proxy appended the real client 2.2.2.2.
    assert client_ip(_request("10.0.0.1", "6.6.6.6, 2.2.2.2"), one) == "2.2.2.2"
    two = settings.model_copy(update={"trusted_proxy_count": 2})
    assert client_ip(_request("10.0.0.1", "6.6.6.6, 2.2.2.2, 10.0.0.9"), two) == "2.2.2.2"


def test_client_ip_falls_back_to_peer_on_short_or_garbage_header(settings: Settings) -> None:
    two = settings.model_copy(update={"trusted_proxy_count": 2})
    assert client_ip(_request("9.9.9.9", "2.2.2.2"), two) == "9.9.9.9"
    one = settings.model_copy(update={"trusted_proxy_count": 1})
    assert client_ip(_request("9.9.9.9", "not-an-ip"), one) == "9.9.9.9"
    assert client_ip(_request("9.9.9.9", None), one) == "9.9.9.9"
