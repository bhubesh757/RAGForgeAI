"""FastAPI dependencies authenticating ``Authorization: Bearer rfk_...`` API-key requests.

This is deliberately separate from JWT user auth (``app.auth.dependencies``): a user
access token is never accepted here and an API key is never accepted for user routes.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps import AppSettings, DbSession
from app.api_keys.rate_limit import api_key_rate_limiter
from app.api_keys.schemas import ApiKeyScope
from app.api_keys.service import authenticate_token
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.db.models import ApiKey

_bearer = HTTPBearer(auto_error=False, scheme_name="ApiKey")


def _limit_for(scope: ApiKeyScope, settings: Settings) -> int:
    if scope is ApiKeyScope.MCP:
        return settings.mcp_rate_limit_requests
    return settings.deployment_rate_limit_requests


def require_api_key(scope: ApiKeyScope) -> Callable[..., Awaitable[ApiKey]]:
    """Dependency factory: authenticate an API key with ``scope`` and apply its rate limit."""

    async def _dependency(
        session: DbSession,
        settings: AppSettings,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> ApiKey:
        if credentials is None or not credentials.credentials:
            raise AuthenticationError("Missing API key (Authorization: Bearer rfk_...)")
        api_key = await authenticate_token(session, credentials.credentials, scope)
        api_key_rate_limiter.hit(
            (scope.value, api_key.id),
            limit=_limit_for(scope, settings),
            window=settings.rate_limit_window_seconds,
        )
        return api_key

    return _dependency


InvokeApiKey = Annotated[ApiKey, Depends(require_api_key(ApiKeyScope.INVOKE))]
McpApiKey = Annotated[ApiKey, Depends(require_api_key(ApiKeyScope.MCP))]
