"""Outbound-URL SSRF guard shared by the MCP client and website sources.

Only ``http``/``https`` URLs are allowed. Cloud metadata endpoints are always refused.
Unless ``allow_private`` is set, the host is resolved and every resulting address must be
public: private, loopback, link-local, multicast, reserved and unspecified ranges are refused
(this also catches decimal/hex/octal IPv4 spellings, because the resolver normalises them).

Callers must never follow redirects blindly: validate every hop. Callers that connect should
use the addresses returned by :func:`validate_url` (IP pinning) to narrow DNS rebinding.
"""

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.config import Settings
from app.core.errors import ValidationFailedError

ALLOWED_SCHEMES = frozenset({"http", "https"})
_DEFAULT_PORTS = {"http": 80, "https": 443}
_METADATA_HOSTS = frozenset({"metadata.google.internal", "metadata", "instance-data"})
_METADATA_ADDRESSES = frozenset(
    {
        ipaddress.ip_address("169.254.169.254"),
        ipaddress.ip_address("169.254.170.2"),
        ipaddress.ip_address("100.100.100.200"),
        ipaddress.ip_address("fd00:ec2::254"),
    }
)

_NUMERIC_LABEL = re.compile(r"(?:\d+|0x[0-9a-f]*)")

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], Awaitable[list[str]]]


class UrlNotAllowedError(ValidationFailedError):
    """The URL is not an allowed outbound target."""

    status_code = 400
    code = "url_not_allowed"


@dataclass(frozen=True)
class ValidatedUrl:
    """A URL that passed the guard, with the public addresses it resolved to."""

    scheme: str
    host: str
    port: int
    addresses: tuple[str, ...]


async def resolve_host(host: str, port: int) -> list[str]:
    """Resolve ``host`` to IP address strings (monkeypatched in tests)."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _normalize(address: IPAddress) -> IPAddress:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def is_public_address(address: IPAddress) -> bool:
    """True for globally routable unicast addresses."""
    address = _normalize(address)
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or not address.is_global
    )


def _is_metadata(address: IPAddress) -> bool:
    return _normalize(address) in _METADATA_ADDRESSES


def _literal_ip(host: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None


async def validate_url(
    url: str,
    *,
    subject: str = "The URL",
    allow_private: bool = False,
    resolver: Resolver | None = None,
    error_cls: type[ValidationFailedError] = UrlNotAllowedError,
    allowed_ports: frozenset[int] | None = None,
) -> ValidatedUrl:
    """Validate ``url`` and return its resolved addresses, or raise ``error_cls``."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise error_cls(f"{subject} is malformed") from None
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise error_cls(f"{subject} must use http or https")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise error_cls(f"{subject} must include a host")
    if parts.username or parts.password:
        raise error_cls(f"{subject} must not contain credentials")
    effective_port = port or _DEFAULT_PORTS[scheme]
    if allowed_ports is not None and effective_port not in allowed_ports:
        raise error_cls(f"{subject} uses a port that is not allowed")
    if host in _METADATA_HOSTS:
        raise error_cls("Cloud metadata endpoints are not allowed")
    literal = _literal_ip(host)
    if literal is not None and _is_metadata(literal):
        raise error_cls("Cloud metadata endpoints are not allowed")
    if literal is None and all(_NUMERIC_LABEL.fullmatch(label) for label in host.split(".")):
        # Decimal/hex/octal/short IPv4 spellings are parsed differently by different resolvers
        # (inet_aton vs glibc vs macOS); refuse anything numeric that is not a canonical IP.
        raise error_cls(f"{subject} resolves to a private or internal network address")
    if allow_private:
        return ValidatedUrl(scheme, host, effective_port, ())
    if literal is not None:
        addresses: list[IPAddress] = [literal]
    else:
        resolve = resolver or resolve_host
        try:
            resolved = await resolve(host, effective_port)
        except OSError:
            raise error_cls(f"{subject} host could not be resolved") from None
        # Unparseable results (e.g. scoped IPv6) map to the unspecified address: fail closed.
        addresses = [_literal_ip(item) or ipaddress.IPv4Address(0) for item in resolved]
        if not addresses:
            raise error_cls(f"{subject} host could not be resolved")
    for address in addresses:
        if _is_metadata(address) or not is_public_address(address):
            raise error_cls(f"{subject} resolves to a private or internal network address")
    return ValidatedUrl(scheme, host, effective_port, tuple(str(a) for a in addresses))


async def check_url_allowed(url: str, settings: Settings) -> None:
    """Raise UrlNotAllowedError (400 ``url_not_allowed``) unless ``url`` is a public http(s) URL.

    Private networks are never allowed here, in any environment.
    """
    del settings  # reserved: kept so callers share one signature with the MCP guard
    await validate_url(url)
