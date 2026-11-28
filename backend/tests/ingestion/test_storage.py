"""Local storage backend: round trip, deletion, and path traversal protection."""

import uuid
from pathlib import Path

import pytest

from app.ingestion.storage import (
    LocalStorageBackend,
    StorageKeyError,
    StorageObjectNotFoundError,
    build_document_key,
    knowledge_base_prefix,
)


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorageBackend:
    return LocalStorageBackend(tmp_path / "root")


async def test_save_read_delete_round_trip(storage: LocalStorageBackend, tmp_path: Path) -> None:
    project_id, kb_id = uuid.uuid4(), uuid.uuid4()
    key = build_document_key(project_id, kb_id, ".pdf")
    assert key.startswith(f"{project_id}/{kb_id}/")
    assert key.endswith(".pdf")
    await storage.save(key, b"data")
    assert await storage.read(key) == b"data"
    assert (tmp_path / "root" / key).is_file()
    await storage.delete(key)
    await storage.delete(key)  # idempotent
    with pytest.raises(StorageObjectNotFoundError):
        await storage.read(key)


async def test_delete_prefix_removes_all_kb_files(storage: LocalStorageBackend) -> None:
    project_id, kb_id, other_kb = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    keys = [build_document_key(project_id, kb_id, ".txt") for _ in range(3)]
    keep = build_document_key(project_id, other_kb, ".txt")
    for key in [*keys, keep]:
        await storage.save(key, b"x")
    await storage.delete_prefix(knowledge_base_prefix(project_id, kb_id))
    for key in keys:
        with pytest.raises(StorageObjectNotFoundError):
            await storage.read(key)
    assert await storage.read(keep) == b"x"
    await storage.delete_prefix(knowledge_base_prefix(project_id, kb_id))  # idempotent


def test_generated_keys_are_unique() -> None:
    project_id, kb_id = uuid.uuid4(), uuid.uuid4()
    assert build_document_key(project_id, kb_id, ".txt") != build_document_key(
        project_id, kb_id, ".txt"
    )


@pytest.mark.parametrize(
    "key",
    ["", "../escape.txt", "a/../../escape.txt", "/etc/passwd", "a//b", "a/./b", "a\\b", ".hidden"],
)
async def test_suspicious_keys_rejected(storage: LocalStorageBackend, key: str) -> None:
    with pytest.raises(StorageKeyError):
        await storage.save(key, b"x")
    with pytest.raises(StorageKeyError):
        await storage.read(key)
