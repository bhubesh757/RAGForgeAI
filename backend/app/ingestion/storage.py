"""File storage abstraction with a local-filesystem backend.

Storage keys are generated server-side (``<project>/<kb>/<uuid><ext>``) and every key is
re-validated before use, so a key can never address a path outside the storage root.
An S3-compatible backend can implement :class:`StorageBackend` later.
"""

import asyncio
import os
import re
import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import Settings

_KEY_SEGMENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_KEY_SEPARATOR = "/"
_TEMP_SUFFIX = ".partial"


class StorageKeyError(ValueError):
    """A storage key is malformed or would escape the storage root."""


class StorageObjectNotFoundError(FileNotFoundError):
    """No object is stored under the requested key."""


def build_document_key(project_id: uuid.UUID, knowledge_base_id: uuid.UUID, extension: str) -> str:
    """Generate a fresh, safe key for a document file."""
    return _KEY_SEPARATOR.join(
        (str(project_id), str(knowledge_base_id), f"{uuid.uuid4().hex}{extension}")
    )


def project_prefix(project_id: uuid.UUID) -> str:
    """Key prefix under which all of a project's files live."""
    return str(project_id)


def knowledge_base_prefix(project_id: uuid.UUID, knowledge_base_id: uuid.UUID) -> str:
    """Key prefix under which all of a knowledge base's files live."""
    return _KEY_SEPARATOR.join((project_prefix(project_id), str(knowledge_base_id)))


class StorageBackend(ABC):
    """Stores opaque bytes under server-generated keys."""

    @abstractmethod
    async def save(self, key: str, data: bytes) -> None:
        """Store ``data`` under ``key`` (atomically replacing any previous object)."""

    @abstractmethod
    async def read(self, key: str) -> bytes:
        """Return the bytes under ``key`` or raise StorageObjectNotFoundError."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete the object under ``key`` (no error if it is already gone)."""

    @abstractmethod
    async def delete_prefix(self, prefix: str) -> None:
        """Delete every object under ``prefix`` (no error if none exist)."""


class LocalStorageBackend(StorageBackend):
    """Stores objects as files below a root directory."""

    def __init__(self, root: Path) -> None:
        """Use ``root`` (created on demand) as the storage root."""
        self._root = root.resolve()

    def _resolve(self, key: str) -> Path:
        """Map a key to a path inside the root, rejecting anything suspicious."""
        segments = key.split(_KEY_SEPARATOR)
        if not key or any(not _KEY_SEGMENT_PATTERN.fullmatch(segment) for segment in segments):
            raise StorageKeyError("Invalid storage key")
        path = self._root.joinpath(*segments).resolve()
        if path == self._root or not path.is_relative_to(self._root):
            raise StorageKeyError("Storage key escapes the storage root")
        return path

    def _save_sync(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(path.name + _TEMP_SUFFIX)
        temp_path.write_bytes(data)
        os.replace(temp_path, path)

    async def save(self, key: str, data: bytes) -> None:
        """Write via a temporary file + atomic rename."""
        await asyncio.to_thread(self._save_sync, self._resolve(key), data)

    async def read(self, key: str) -> bytes:
        """Read the whole file."""
        path = self._resolve(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError:
            raise StorageObjectNotFoundError(key) from None

    async def delete(self, key: str) -> None:
        """Remove the file if present."""
        await asyncio.to_thread(self._resolve(key).unlink, missing_ok=True)

    async def delete_prefix(self, prefix: str) -> None:
        """Remove the directory for ``prefix`` recursively if present."""
        await asyncio.to_thread(shutil.rmtree, self._resolve(prefix), ignore_errors=True)


def get_storage(settings: Settings) -> StorageBackend:
    """Return the configured storage backend."""
    return LocalStorageBackend(settings.storage_root)
