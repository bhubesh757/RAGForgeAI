"""Client IP resolution behind a known number of trusted reverse proxies.

``X-Forwarded-For`` is attacker-controlled on its left side: every proxy appends the address
it received the request from. With ``trusted_proxy_count = n`` only the n-th entry from the
right (appended by our outermost trusted proxy) is believed; everything to its left is ignored.
With ``n = 0`` the header is ignored entirely and the socket peer is used.
"""

import ipaddress

from fastapi import Request

from app.core.config import Settings

_FALLBACK = "unknown"


def _valid(candidate: str) -> str | None:
    try:
        return str(ipaddress.ip_address(candidate.strip().strip("[]")))
    except ValueError:
        return None


def client_ip(request: Request, settings: Settings) -> str:
    """Best-effort client IP for rate limiting (never raises)."""
    peer = request.client.host if request.client else _FALLBACK
    count = settings.trusted_proxy_count
    if count <= 0:
        return peer
    header = request.headers.get("x-forwarded-for", "")
    entries = [item for item in (part.strip() for part in header.split(",")) if item]
    if len(entries) < count:
        return peer
    return _valid(entries[-count]) or peer
