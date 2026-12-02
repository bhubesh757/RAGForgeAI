"""API key lifecycle: create (token shown once), list, revoke, and token authentication."""

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_keys.schemas import ApiKeyCreate, ApiKeyScope, ApiKeyUpdate
from app.audit.service import record_audit
from app.core.config import Settings
from app.core.errors import (
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.db.base import utcnow
from app.db.models import ApiKey, User
from app.projects.access import get_accessible_project

TOKEN_PREFIX = "rfk_"  # noqa: S105  (public token prefix, not a secret)


def hash_token(token: str) -> str:
    """SHA-256 hex digest of a token (tokens are high-entropy, so no salt/KDF is needed)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token(settings: Settings) -> str:
    """A new random ``rfk_`` token."""
    return TOKEN_PREFIX + secrets.token_urlsafe(settings.api_key_random_bytes)


async def list_api_keys(session: AsyncSession, user: User, project_id: uuid.UUID) -> list[ApiKey]:
    """Keys of a project (revoked included), newest first."""
    project = await get_accessible_project(session, project_id, user)
    result = await session.scalars(
        select(ApiKey)
        .where(ApiKey.project_id == project.id)
        .order_by(ApiKey.created_at.desc(), ApiKey.id)
    )
    return list(result)


async def create_api_key(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    data: ApiKeyCreate,
    settings: Settings,
) -> tuple[ApiKey, str]:
    """Create a key; returns the row and the plaintext token (never stored)."""
    project = await get_accessible_project(session, project_id, user)
    token = generate_token(settings)
    scopes = sorted({scope.value for scope in data.scopes})
    api_key = ApiKey(
        project_id=project.id,
        name=data.name.strip(),
        prefix=token[: settings.api_key_display_prefix_chars],
        key_hash=hash_token(token),
        scopes=scopes,
        created_by=user.id,
    )
    session.add(api_key)
    await session.flush()
    await session.refresh(api_key)
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=project.id,
        action="api_key.created",
        target_type="api_key",
        target_id=api_key.id,
        metadata={"name": api_key.name, "scopes": scopes, "prefix": api_key.prefix},
    )
    return api_key, token


async def revoke_api_key(
    session: AsyncSession, user: User, project_id: uuid.UUID, key_id: uuid.UUID
) -> None:
    """Revoke a key (idempotent); the row is kept for auditing."""
    project = await get_accessible_project(session, project_id, user)
    api_key = await session.scalar(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.project_id == project.id)
    )
    if api_key is None:
        raise NotFoundError("API key not found")
    if api_key.revoked_at is None:
        api_key.revoked_at = utcnow()
        await record_audit(
            session,
            actor_user_id=user.id,
            project_id=project.id,
            action="api_key.revoked",
            target_type="api_key",
            target_id=api_key.id,
            metadata={"name": api_key.name, "prefix": api_key.prefix},
        )
    await session.flush()


async def update_api_key(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    key_id: uuid.UUID,
    data: ApiKeyUpdate,
    settings: Settings,
) -> ApiKey:
    """Set or clear the per-key rate limit (clamped by ``api_key_max_rate_per_min``)."""
    project = await get_accessible_project(session, project_id, user)
    api_key = await session.scalar(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.project_id == project.id)
    )
    if api_key is None:
        raise NotFoundError("API key not found")
    if "rate_limit_per_minute" in data.model_fields_set:
        value = data.rate_limit_per_minute
        if value is not None and value > settings.api_key_max_rate_per_min:
            raise ValidationFailedError(
                f"rate_limit_per_minute may not exceed {settings.api_key_max_rate_per_min}"
            )
        api_key.rate_limit_per_minute = value
    await session.flush()
    await session.refresh(api_key)
    return api_key


async def authenticate_token(session: AsyncSession, token: str, scope: ApiKeyScope) -> ApiKey:
    """Resolve an ``rfk_`` token to an active key holding ``scope``; records ``last_used_at``.

    Raises AuthenticationError (401) for unknown/revoked/malformed tokens and
    PermissionDeniedError (403) when the key lacks the scope.
    """
    if not token.startswith(TOKEN_PREFIX):
        raise AuthenticationError("Invalid API key")
    api_key = await session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_token(token)))
    if api_key is None or api_key.revoked_at is not None:
        raise AuthenticationError("Invalid or revoked API key")
    if scope.value not in api_key.scopes:
        raise PermissionDeniedError(f"This API key does not have the '{scope.value}' scope")
    api_key.last_used_at = utcnow()
    await session.flush()
    return api_key
