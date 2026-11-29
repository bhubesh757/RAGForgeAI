"""Public URL construction for deployments and the MCP endpoint."""

from fastapi import Request

from app.core.config import Settings


def public_base_url(request: Request | None, settings: Settings) -> str:
    """``public_api_base_url`` if set, else the request's base URL (no trailing slash)."""
    if settings.public_api_base_url:
        return settings.public_api_base_url.rstrip("/")
    if request is not None:
        return str(request.base_url).rstrip("/")
    return ""


def api_url(base_url: str, settings: Settings, path: str) -> str:
    """Absolute URL of an API path under ``api_prefix``."""
    return f"{base_url}{settings.api_prefix}{path}"


def invoke_url(base_url: str, settings: Settings, slug: str) -> str:
    """Public invoke URL of a deployment."""
    return api_url(base_url, settings, f"/public/deployments/{slug}/invoke")
