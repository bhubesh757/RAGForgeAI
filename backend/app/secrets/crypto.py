"""AES-256-GCM encryption of secret values with the project/name bound as AAD."""

import base64
import os
import uuid
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import Settings

CURRENT_KEY_VERSION = 1
KEY_BYTES = 32
NONCE_BYTES = 12
HKDF_INFO = b"ragforge-secrets-v1"
PREVIEW_MIN_VALUE_LENGTH = 12
PREVIEW_CHARS = 4
PREVIEW_MASK = "••••"


class SecretDecryptionError(Exception):
    """Ciphertext could not be authenticated (wrong key, AAD or tampering)."""


@dataclass(frozen=True)
class EncryptedValue:
    """Encrypted payload as persisted."""

    ciphertext: bytes
    nonce: bytes
    key_version: int


def derive_key(settings: Settings) -> bytes:
    """Return the 32-byte data key: the explicit key if set, else HKDF-SHA256(jwt_secret)."""
    explicit = settings.secrets_encryption_key
    if explicit is not None and explicit.get_secret_value():
        value = explicit.get_secret_value()
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    return HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=HKDF_INFO).derive(
        settings.jwt_secret.get_secret_value().encode()
    )


def aad_for(project_id: uuid.UUID, name: str) -> bytes:
    """Associated data binding a ciphertext to its project and secret name."""
    return f"{project_id}:{name}".encode()


def user_key_aad(key_id: uuid.UUID) -> bytes:
    """Associated data binding a personal LLM key ciphertext to its row id."""
    return f"user-llm-key:{key_id}".encode()


def encrypt_with_aad(settings: Settings, aad: bytes, value: str) -> EncryptedValue:
    """Encrypt ``value`` bound to ``aad`` with a fresh random nonce."""
    nonce = os.urandom(NONCE_BYTES)
    ciphertext = AESGCM(derive_key(settings)).encrypt(nonce, value.encode(), aad)
    return EncryptedValue(ciphertext=ciphertext, nonce=nonce, key_version=CURRENT_KEY_VERSION)


def decrypt_with_aad(
    settings: Settings, aad: bytes, ciphertext: bytes, nonce: bytes, key_version: int
) -> str:
    """Decrypt; raises :class:`SecretDecryptionError` if authentication fails."""
    if key_version != CURRENT_KEY_VERSION:
        raise SecretDecryptionError("Unsupported secret key version")
    try:
        return AESGCM(derive_key(settings)).decrypt(nonce, ciphertext, aad).decode()
    except InvalidTag:
        raise SecretDecryptionError("Secret could not be decrypted") from None


def encrypt_value(
    settings: Settings, project_id: uuid.UUID, name: str, value: str
) -> EncryptedValue:
    """Encrypt ``value`` for ``(project_id, name)`` with a fresh random nonce."""
    return encrypt_with_aad(settings, aad_for(project_id, name), value)


def decrypt_value(
    settings: Settings,
    project_id: uuid.UUID,
    name: str,
    ciphertext: bytes,
    nonce: bytes,
    key_version: int = CURRENT_KEY_VERSION,
) -> str:
    """Decrypt a stored value; raises :class:`SecretDecryptionError` if authentication fails."""
    return decrypt_with_aad(settings, aad_for(project_id, name), ciphertext, nonce, key_version)


def make_preview(value: str) -> str:
    """Last four characters, only for values long enough not to leak a meaningful part."""
    return value[-PREVIEW_CHARS:] if len(value) >= PREVIEW_MIN_VALUE_LENGTH else ""


def display_preview(preview: str) -> str:
    """Masked preview shown to clients (``""`` when none is stored)."""
    return f"{PREVIEW_MASK}{preview}" if preview else ""
