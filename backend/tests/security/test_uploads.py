"""Upload hardening: size limit, extension/signature checks, and path-traversal-safe storage."""

from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from tests.conftest import DrainJobs
from tests.security.conftest import API, assert_created

pytestmark = pytest.mark.integration

SMALL_LIMIT_BYTES = 2048
PNG_MAGIC = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


@pytest.fixture
async def documents_url(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> str:
    """Documents collection URL of a fresh project + knowledge base."""
    project = assert_created(
        await client.post(f"{API}/projects", json={"name": "uploads"}, headers=auth_headers)
    )
    kb = assert_created(
        await client.post(
            f"{API}/projects/{project['id']}/knowledge-bases",
            json={"name": "uploads"},
            headers=auth_headers,
        )
    )
    return f"{API}/projects/{project['id']}/knowledge-bases/{kb['id']}/documents"


ESCAPE_TARGET = Path("/tmp/ragforge-traversal.txt")  # noqa: S108


def _stored_files(settings: Settings) -> list[Path]:
    root = Path(settings.storage_root)
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def _assert_storage_contained(settings: Settings) -> None:
    """Every stored file lives under storage_root and none uses the client-supplied name."""
    root = Path(settings.storage_root).resolve()
    for stored in _stored_files(settings):
        assert stored.resolve().is_relative_to(root), stored
        assert stored.name != ESCAPE_TARGET.name, "client filename used on disk"


async def test_oversize_upload_rejected_and_not_stored(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    documents_url: str,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_upload_bytes", SMALL_LIMIT_BYTES)
    before = set(_stored_files(settings))
    response = await client.post(
        documents_url,
        files={"file": ("big.txt", b"a" * (SMALL_LIMIT_BYTES + 1), "text/plain")},
        headers=auth_headers,
    )
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == "payload_too_large"
    assert set(_stored_files(settings)) == before


@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("report.pdf", b"this is not a pdf at all", "application/pdf"),
        (
            "report.docx",
            b"plain text pretending to be docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("payload.exe", b"MZ\x90\x00\x03\x00\x00\x00", "application/octet-stream"),
        ("page.html", b"<script>alert(1)</script>", "text/html"),
        ("notes", b"no extension", "text/plain"),
    ],
)
async def test_spoofed_or_unsupported_types_rejected(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    documents_url: str,
    filename: str,
    content: bytes,
    content_type: str,
) -> None:
    response = await client.post(
        documents_url, files={"file": (filename, content, content_type)}, headers=auth_headers
    )
    assert response.status_code == 415, response.text
    assert response.json()["error"]["code"] == "unsupported_media_type"


async def test_binary_disguised_as_text_never_indexed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    documents_url: str,
    drain_jobs: DrainJobs,
) -> None:
    """A PNG renamed .txt is rejected at upload (415) or fails ingestion; it is never indexed."""
    response = await client.post(
        documents_url,
        files={"file": ("image.txt", PNG_MAGIC + bytes(range(256)), "text/plain")},
        headers=auth_headers,
    )
    if response.status_code == 415:
        return
    assert response.status_code == 202, response.text
    await drain_jobs()
    document = await client.get(f"{documents_url}/{response.json()['id']}", headers=auth_headers)
    assert document.json()["status"] == "failed", document.text


@pytest.mark.parametrize(
    "filename",
    [
        "../../../../../../tmp/ragforge-traversal.txt",
        "..\\..\\..\\ragforge-traversal.txt",
        "/etc/ragforge-traversal.txt",
        "nested/../../ragforge-traversal.txt",
        "....//....//ragforge-traversal.txt",
    ],
)
async def test_path_traversal_filenames_are_neutralized(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    documents_url: str,
    settings: Settings,
    filename: str,
) -> None:
    existed_before = ESCAPE_TARGET.exists()  # noqa: ASYNC240
    response = await client.post(
        documents_url,
        files={"file": (filename, b"harmless text content\n", "text/plain")},
        headers=auth_headers,
    )
    assert response.status_code in {202, 400, 415, 422}, response.text
    assert ESCAPE_TARGET.exists() == existed_before  # noqa: ASYNC240
    _assert_storage_contained(settings)
    if response.status_code == 202:
        display_name = response.json()["filename"]
        assert "/" not in display_name
        assert "\\" not in display_name
        assert not display_name.startswith(".")
