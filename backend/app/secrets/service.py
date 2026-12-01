"""Secret CRUD and server-side value resolution. Values are never logged or returned."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core.config import Settings, get_settings
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationFailedError
from app.db.base import utcnow
from app.db.models import ProjectSecret, User
from app.projects.access import get_accessible_project
from app.secrets.crypto import (
    SecretDecryptionError,
    decrypt_value,
    encrypt_value,
    make_preview,
)
from app.secrets.schemas import SecretCreate, SecretUpdate, is_valid_secret_name


class SecretNotFoundError(NotFoundError):
    """No secret with that name exists in the project."""

    code = "secret_not_found"


class SecretUnreadableError(AppError):
    """A stored secret failed authentication (key changed or data tampered)."""

    status_code = 422
    code = "secret_unreadable"


def _check_value_length(value: str, settings: Settings) -> None:
    if len(value) > settings.secret_value_max_chars:
        raise ValidationFailedError(
            f"The secret value exceeds {settings.secret_value_max_chars} characters",
            details={"field": "value"},
        )


async def list_secrets(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[ProjectSecret]:
    """Secrets of an accessible project, ordered by name."""
    project = await get_accessible_project(session, project_id, user)
    result = await session.scalars(
        select(ProjectSecret)
        .where(ProjectSecret.project_id == project.id)
        .order_by(ProjectSecret.name)
    )
    return list(result)


async def _get(
    session: AsyncSession, user: User, project_id: uuid.UUID, secret_id: uuid.UUID
) -> ProjectSecret:
    project = await get_accessible_project(session, project_id, user)
    secret = await session.scalar(
        select(ProjectSecret).where(
            ProjectSecret.id == secret_id, ProjectSecret.project_id == project.id
        )
    )
    if secret is None:
        raise SecretNotFoundError("Secret not found")
    return secret


async def create_secret(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    body: SecretCreate,
    settings: Settings,
) -> ProjectSecret:
    """Encrypt and store a new secret; 409 when the name already exists."""
    project = await get_accessible_project(session, project_id, user)
    _check_value_length(body.value, settings)
    exists = await session.scalar(
        select(ProjectSecret.id).where(
            ProjectSecret.project_id == project.id, ProjectSecret.name == body.name
        )
    )
    if exists is not None:
        raise ConflictError(f"A secret named '{body.name}' already exists in this project")
    encrypted = encrypt_value(settings, project.id, body.name, body.value)
    secret = ProjectSecret(
        project_id=project.id,
        name=body.name,
        description=body.description,
        ciphertext=encrypted.ciphertext,
        nonce=encrypted.nonce,
        key_version=encrypted.key_version,
        preview=make_preview(body.value),
        created_by=user.id,
    )
    session.add(secret)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise ConflictError(
            f"A secret named '{body.name}' already exists in this project"
        ) from None
    await session.refresh(secret)
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=project.id,
        action="secret.created",
        target_type="secret",
        target_id=secret.id,
        metadata={"name": secret.name},
    )
    return secret


async def update_secret(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    secret_id: uuid.UUID,
    body: SecretUpdate,
    settings: Settings,
) -> ProjectSecret:
    """Rotate the value and/or change the description."""
    secret = await _get(session, user, project_id, secret_id)
    if body.value is not None:
        _check_value_length(body.value, settings)
        encrypted = encrypt_value(settings, secret.project_id, secret.name, body.value)
        secret.ciphertext = encrypted.ciphertext
        secret.nonce = encrypted.nonce
        secret.key_version = encrypted.key_version
        secret.preview = make_preview(body.value)
    if body.description is not None:
        secret.description = body.description
    await session.flush()
    await session.refresh(secret)
    return secret


async def delete_secret(
    session: AsyncSession, user: User, project_id: uuid.UUID, secret_id: uuid.UUID
) -> None:
    """Delete a secret."""
    secret = await _get(session, user, project_id, secret_id)
    await record_audit(
        session,
        actor_user_id=user.id,
        project_id=secret.project_id,
        action="secret.deleted",
        target_type="secret",
        target_id=secret.id,
        metadata={"name": secret.name},
    )
    await session.delete(secret)
    await session.flush()


async def find_secret_value(session: AsyncSession, project_id: uuid.UUID, name: str) -> str | None:
    """Decrypted value of ``name`` in the project, or ``None`` if absent (marks it used)."""
    if not is_valid_secret_name(name):
        return None
    secret = await session.scalar(
        select(ProjectSecret).where(
            ProjectSecret.project_id == project_id, ProjectSecret.name == name
        )
    )
    if secret is None:
        return None
    try:
        value = decrypt_value(
            get_settings(),
            secret.project_id,
            secret.name,
            secret.ciphertext,
            secret.nonce,
            secret.key_version,
        )
    except SecretDecryptionError:
        raise SecretUnreadableError(
            f"Secret '{name}' could not be decrypted; re-enter its value"
        ) from None
    await session.execute(
        update(ProjectSecret).where(ProjectSecret.id == secret.id).values(last_used_at=utcnow())
    )
    return value


async def resolve_secret_value(session: AsyncSession, project_id: uuid.UUID, name: str) -> str:
    """Like :func:`find_secret_value` but raises ``SecretNotFoundError`` (code
    ``secret_not_found``) when the secret does not exist."""
    value = await find_secret_value(session, project_id, name)
    if value is None:
        raise SecretNotFoundError(f"Secret '{name}' was not found in this project")
    return value


async def secret_exists(session: AsyncSession, project_id: uuid.UUID, name: str) -> bool:
    """Whether the project has a secret called ``name`` (no decryption)."""
    return (
        await session.scalar(
            select(ProjectSecret.id).where(
                ProjectSecret.project_id == project_id, ProjectSecret.name == name
            )
        )
        is not None
    )
