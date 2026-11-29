"""AES-256-GCM crypto: round trip, AAD binding, tampering, key derivation, settings."""

import base64
import os
import uuid

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.secrets.crypto import (
    SecretDecryptionError,
    decrypt_value,
    derive_key,
    display_preview,
    encrypt_value,
    make_preview,
)

PROJECT = uuid.uuid4()
VALUE = "super-secret-provider-key-1234"


def _settings(**kw: object) -> Settings:
    return Settings(jwt_secret=SecretStr("j" * 40), **kw)  # type: ignore[arg-type]


def test_round_trip_and_unique_nonces() -> None:
    s = _settings()
    a = encrypt_value(s, PROJECT, "MY_KEY", VALUE)
    b = encrypt_value(s, PROJECT, "MY_KEY", VALUE)
    assert a.nonce != b.nonce
    assert a.ciphertext != b.ciphertext
    assert VALUE.encode() not in a.ciphertext
    assert decrypt_value(s, PROJECT, "MY_KEY", a.ciphertext, a.nonce, a.key_version) == VALUE


def test_wrong_aad_fails() -> None:
    s = _settings()
    e = encrypt_value(s, PROJECT, "MY_KEY", VALUE)
    with pytest.raises(SecretDecryptionError):
        decrypt_value(s, PROJECT, "OTHER", e.ciphertext, e.nonce)
    with pytest.raises(SecretDecryptionError):
        decrypt_value(s, uuid.uuid4(), "MY_KEY", e.ciphertext, e.nonce)


def test_tampering_and_wrong_key_fail() -> None:
    s = _settings()
    e = encrypt_value(s, PROJECT, "MY_KEY", VALUE)
    flipped = bytes([e.ciphertext[0] ^ 1]) + e.ciphertext[1:]
    with pytest.raises(SecretDecryptionError):
        decrypt_value(s, PROJECT, "MY_KEY", flipped, e.nonce)
    other = Settings(jwt_secret=SecretStr("k" * 40))
    with pytest.raises(SecretDecryptionError):
        decrypt_value(other, PROJECT, "MY_KEY", e.ciphertext, e.nonce)
    with pytest.raises(SecretDecryptionError):
        decrypt_value(s, PROJECT, "MY_KEY", e.ciphertext, e.nonce, key_version=99)


def test_hkdf_fallback_is_deterministic_and_explicit_key_wins() -> None:
    s = _settings()
    assert derive_key(s) == derive_key(_settings())
    assert len(derive_key(s)) == 32
    raw = os.urandom(32)
    explicit = _settings(secrets_encryption_key=SecretStr(base64.urlsafe_b64encode(raw).decode()))
    assert derive_key(explicit) == raw
    assert derive_key(explicit) != derive_key(s)
    e = encrypt_value(explicit, PROJECT, "K", VALUE)
    with pytest.raises(SecretDecryptionError):
        decrypt_value(s, PROJECT, "K", e.ciphertext, e.nonce)


def test_invalid_explicit_key_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(secrets_encryption_key=SecretStr("not-32-bytes"))
    with pytest.raises(ValidationError):
        _settings(secrets_encryption_key=SecretStr("!!!!"))


def test_production_requires_real_jwt_secret_even_for_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production")  # type: ignore[arg-type]
    ok = Settings(environment="production", jwt_secret=SecretStr("p" * 40))  # type: ignore[arg-type]
    assert len(derive_key(ok)) == 32


def test_preview_rules() -> None:
    assert make_preview("short") == ""
    assert make_preview("a" * 11) == ""
    assert make_preview("x" * 8 + "abcd") == "abcd"
    assert display_preview("abcd").endswith("abcd")
    assert display_preview("abcd").startswith("•")
    assert display_preview("") == ""
