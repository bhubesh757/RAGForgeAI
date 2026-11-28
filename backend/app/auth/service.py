"""Registration and login domain logic."""

from functools import cache

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import LoginRequest, RegisterRequest
from app.auth.security import hash_password, verify_password
from app.core.config import Settings
from app.core.errors import AuthenticationError, ConflictError, ValidationFailedError
from app.db.models import Organization, User

_BAD_CREDENTIALS = "Invalid email or password"
_TIMING_EQUALIZER_PASSWORD = "timing-equalizer-not-a-real-password"  # noqa: S105


@cache
def _dummy_hash() -> str:
    """A real Argon2 hash verified for unknown emails so timing does not leak existence."""
    return hash_password(_TIMING_EQUALIZER_PASSWORD)


def _check_password_policy(password: str, settings: Settings) -> None:
    if not settings.min_password_length <= len(password) <= settings.max_password_length:
        raise ValidationFailedError(
            f"Password must be between {settings.min_password_length} and "
            f"{settings.max_password_length} characters",
            details={"field": "password"},
        )


async def register_user(
    session: AsyncSession, request: RegisterRequest, settings: Settings
) -> User:
    """Create a personal organization and its first user; raises ConflictError on reuse."""
    _check_password_policy(request.password, settings)
    if await session.scalar(select(User.id).where(User.email == request.email)) is not None:
        raise ConflictError("An account with this email already exists")
    organization = Organization(name=f"{request.display_name}'s workspace")
    session.add(organization)
    await session.flush()
    user = User(
        organization_id=organization.id,
        email=request.email,
        password_hash=hash_password(request.password),
        display_name=request.display_name,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:  # concurrent registration with the same email
        raise ConflictError("An account with this email already exists") from exc
    await session.refresh(user)
    return user


async def authenticate_user(
    session: AsyncSession, request: LoginRequest, settings: Settings
) -> User:
    """Return the user for valid credentials; every failure raises the same error."""
    if len(request.password) > settings.max_password_length:
        raise AuthenticationError(_BAD_CREDENTIALS)
    user = await session.scalar(select(User).where(User.email == request.email))
    if user is None:
        verify_password(_dummy_hash(), request.password)
        raise AuthenticationError(_BAD_CREDENTIALS)
    if not verify_password(user.password_hash, request.password):
        raise AuthenticationError(_BAD_CREDENTIALS)
    return user
