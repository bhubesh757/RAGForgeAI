"""Authentication dependency resolving the current user from a bearer token."""

from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps import AppSettings, DbSession
from app.auth.security import decode_access_token
from app.core.errors import AuthenticationError
from app.db.models import User

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    session: DbSession,
    settings: AppSettings,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    access_token: Annotated[str | None, Query(include_in_schema=False)] = None,
) -> User:
    """Return the authenticated user.

    The ``access_token`` query parameter exists only because browser EventSource (SSE)
    cannot send headers; the header takes precedence.
    """
    token = credentials.credentials if credentials else access_token
    if not token:
        raise AuthenticationError("Missing bearer token")
    user_id = decode_access_token(token, settings)
    user = await session.get(User, user_id)
    if user is None:
        raise AuthenticationError("User no longer exists")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
