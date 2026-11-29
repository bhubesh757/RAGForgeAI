"""Personal LLM API keys: owner-only CRUD and resolution. Values are never logged/returned."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ApiModel, RequestModel
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.base import utcnow
from app.db.models import User, UserLlmKey
from app.db.models.llm_keys import LLM_KEY_LABEL_MAX_LENGTH
from app.secrets.crypto import (
    SecretDecryptionError,
    decrypt_with_aad,
    display_preview,
    encrypt_with_aad,
    make_preview,
    user_key_aad,
)
from app.secrets.service import SecretUnreadableError

KEY_PROVIDERS = ("gemini", "anthropic", "openai")
INVALID_CREDENTIAL_CODE = "llm_credential_invalid"


class LlmCredentialError(ValidationFailedError):
    """A credential reference does not resolve to a usable key."""

    code = INVALID_CREDENTIAL_CODE


class LlmKeyCreate(RequestModel):
    """Add a personal key."""

    provider: str
    label: str = Field(min_length=1, max_length=LLM_KEY_LABEL_MAX_LENGTH)
    api_key: str = Field(min_length=1, max_length=100_000, repr=False)
    is_default: bool = False


class LlmKeyUpdate(RequestModel):
    """Rename, rotate or make default."""

    label: str | None = Field(default=None, min_length=1, max_length=LLM_KEY_LABEL_MAX_LENGTH)
    api_key: str | None = Field(default=None, min_length=1, max_length=100_000, repr=False)
    is_default: bool | None = None


class LlmKeyOut(ApiModel):
    """Key metadata (never the value)."""

    id: uuid.UUID
    provider: str
    label: str
    preview: str
    is_default: bool
    created_at: datetime
    updated_at: datetime
    last_used_at: datetime | None


class LlmKeyList(BaseModel):
    """List wrapper."""

    items: list[LlmKeyOut]


def to_out(key: UserLlmKey) -> LlmKeyOut:
    """Serialize with the masked preview."""
    return LlmKeyOut.model_validate(key).model_copy(
        update={"preview": display_preview(key.preview)}
    )


def _check_value(value: str, settings: Settings) -> None:
    if len(value) > settings.secret_value_max_chars:
        raise ValidationFailedError(
            f"The key exceeds {settings.secret_value_max_chars} characters",
            details={"field": "api_key"},
        )


async def _unset_defaults(
    session: AsyncSession, user_id: uuid.UUID, provider: str, except_id: uuid.UUID
) -> None:
    await session.execute(
        update(UserLlmKey)
        .where(
            UserLlmKey.user_id == user_id,
            UserLlmKey.provider == provider,
            UserLlmKey.id != except_id,
        )
        .values(is_default=False)
    )


async def list_keys(session: AsyncSession, user: User) -> list[UserLlmKey]:
    """The caller's own keys."""
    result = await session.scalars(
        select(UserLlmKey)
        .where(UserLlmKey.user_id == user.id)
        .order_by(UserLlmKey.provider, UserLlmKey.created_at)
    )
    return list(result)


async def _own(session: AsyncSession, user: User, key_id: uuid.UUID) -> UserLlmKey:
    key = await session.scalar(
        select(UserLlmKey).where(UserLlmKey.id == key_id, UserLlmKey.user_id == user.id)
    )
    if key is None:
        raise NotFoundError("API key not found")
    return key


async def create_key(
    session: AsyncSession, user: User, body: LlmKeyCreate, settings: Settings
) -> UserLlmKey:
    """Store an encrypted key. The user's first key per provider becomes the default."""
    if body.provider not in KEY_PROVIDERS:
        raise ValidationFailedError(
            f"Provider '{body.provider}' does not use an API key",
            details={"field": "provider", "available": list(KEY_PROVIDERS)},
        )
    _check_value(body.api_key, settings)
    key_id = uuid.uuid4()
    existing = await session.scalar(
        select(UserLlmKey.id).where(
            UserLlmKey.user_id == user.id, UserLlmKey.provider == body.provider
        )
    )
    encrypted = encrypt_with_aad(settings, user_key_aad(key_id), body.api_key)
    key = UserLlmKey(
        id=key_id,
        organization_id=user.organization_id,
        user_id=user.id,
        provider=body.provider,
        label=body.label.strip() or body.provider,
        ciphertext=encrypted.ciphertext,
        nonce=encrypted.nonce,
        key_version=encrypted.key_version,
        preview=make_preview(body.api_key),
        is_default=body.is_default or existing is None,
    )
    session.add(key)
    await session.flush()
    if key.is_default:
        await _unset_defaults(session, user.id, key.provider, key.id)
    await session.refresh(key)
    return key


async def update_key(
    session: AsyncSession,
    user: User,
    key_id: uuid.UUID,
    body: LlmKeyUpdate,
    settings: Settings,
) -> UserLlmKey:
    """Rename, rotate and/or set default (which unsets the others of that provider)."""
    key = await _own(session, user, key_id)
    if body.label is not None:
        key.label = body.label.strip() or key.label
    if body.api_key is not None:
        _check_value(body.api_key, settings)
        encrypted = encrypt_with_aad(settings, user_key_aad(key.id), body.api_key)
        key.ciphertext, key.nonce = encrypted.ciphertext, encrypted.nonce
        key.key_version = encrypted.key_version
        key.preview = make_preview(body.api_key)
    if body.is_default is not None:
        key.is_default = body.is_default
    await session.flush()
    if key.is_default:
        await _unset_defaults(session, user.id, key.provider, key.id)
    await session.refresh(key)
    return key


async def delete_key(session: AsyncSession, user: User, key_id: uuid.UUID) -> None:
    """Delete one of the caller's keys."""
    key = await _own(session, user, key_id)
    await session.delete(key)
    await session.flush()


async def key_value(session: AsyncSession, key: UserLlmKey) -> str:
    """Decrypt ``key`` and mark it used."""
    try:
        value = decrypt_with_aad(
            get_settings(), user_key_aad(key.id), key.ciphertext, key.nonce, key.key_version
        )
    except SecretDecryptionError:
        raise SecretUnreadableError(
            f"API key '{key.label}' could not be decrypted; re-enter it"
        ) from None
    await session.execute(
        update(UserLlmKey).where(UserLlmKey.id == key.id).values(last_used_at=utcnow())
    )
    return value


async def get_org_key(
    session: AsyncSession, organization_id: uuid.UUID, key_id: uuid.UUID, provider: str
) -> UserLlmKey:
    """A personal key usable by the organization's projects, matching ``provider``."""
    key = await session.scalar(
        select(UserLlmKey).where(
            UserLlmKey.id == key_id, UserLlmKey.organization_id == organization_id
        )
    )
    if key is None or key.provider != provider:
        raise LlmCredentialError(
            f"The selected API key is not available for provider '{provider}'",
            details={"field": "credential"},
        )
    return key


async def default_org_key(
    session: AsyncSession, organization_id: uuid.UUID, provider: str
) -> UserLlmKey | None:
    """Oldest default personal key of ``provider`` among the organization's users."""
    return await session.scalar(
        select(UserLlmKey)
        .where(
            UserLlmKey.organization_id == organization_id,
            UserLlmKey.provider == provider,
            UserLlmKey.is_default.is_(True),
        )
        .order_by(UserLlmKey.created_at)
        .limit(1)
    )
