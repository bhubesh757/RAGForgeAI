"""DB-free security checks: JWT validation and production configuration hardening."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import SecretStr, ValidationError

from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.config import Environment, Settings
from app.core.errors import AuthenticationError

STRONG_SECRET = "s" * 48
OTHER_SECRET = "o" * 48


def _settings(**overrides: object) -> Settings:
    """Settings built only from ``overrides`` (no environment variables or .env files)."""
    return Settings.model_validate(overrides)


def test_production_refuses_default_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET must be set"):
        _settings(environment=Environment.PRODUCTION)


def test_production_refuses_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        _settings(environment=Environment.PRODUCTION, jwt_secret=SecretStr("short-secret"))


def test_production_refuses_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard CORS"):
        _settings(
            environment=Environment.PRODUCTION,
            jwt_secret=SecretStr(STRONG_SECRET),
            cors_origins=["*"],
        )


def test_production_accepts_hardened_settings() -> None:
    settings = _settings(
        environment=Environment.PRODUCTION,
        jwt_secret=SecretStr(STRONG_SECRET),
        cors_origins=["https://app.example.com"],
    )
    assert settings.environment is Environment.PRODUCTION


def test_secrets_are_not_rendered_in_settings_repr() -> None:
    settings = _settings(
        jwt_secret=SecretStr(STRONG_SECRET), anthropic_api_key=SecretStr(OTHER_SECRET)
    )
    rendered = f"{settings!r} {settings.model_dump_json()}"
    assert STRONG_SECRET not in rendered
    assert OTHER_SECRET not in rendered


def test_token_round_trip() -> None:
    settings = _settings(jwt_secret=SecretStr(STRONG_SECRET))
    user_id = uuid.uuid4()
    assert decode_access_token(create_access_token(user_id, settings), settings) == user_id


def test_token_signed_with_other_secret_rejected() -> None:
    issuer = _settings(jwt_secret=SecretStr(OTHER_SECRET))
    verifier = _settings(jwt_secret=SecretStr(STRONG_SECRET))
    with pytest.raises(AuthenticationError):
        decode_access_token(create_access_token(uuid.uuid4(), issuer), verifier)


def test_unsigned_alg_none_token_rejected() -> None:
    settings = _settings(jwt_secret=SecretStr(STRONG_SECRET))
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "iat": now, "exp": now + timedelta(minutes=5), "typ": "access"},
        key=None,
        algorithm="none",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


@pytest.mark.parametrize(
    "claims_patch",
    [
        {"exp": -1},
        {"typ": "refresh"},
        {"typ": None},
        {"sub": None},
        {"sub": "not-a-uuid"},
        {"iat": None},
    ],
)
def test_invalid_claims_rejected(claims_patch: dict[str, object]) -> None:
    settings = _settings(jwt_secret=SecretStr(STRONG_SECRET))
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "typ": "access",
    }
    for key, value in claims_patch.items():
        if value is None:
            claims.pop(key)
        elif key == "exp":
            claims[key] = now - timedelta(seconds=1)
        else:
            claims[key] = value
    token = jwt.encode(claims, STRONG_SECRET, settings.jwt_algorithm)
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_password_hashing_is_argon2id_and_salted() -> None:
    first = hash_password("correct-horse-battery")
    second = hash_password("correct-horse-battery")
    assert first.startswith("$argon2id$")
    assert first != second
    assert verify_password(first, "correct-horse-battery")
    assert not verify_password(first, "wrong-password")
    assert not verify_password("not-a-hash", "correct-horse-battery")
