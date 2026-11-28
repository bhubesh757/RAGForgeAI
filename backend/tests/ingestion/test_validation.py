"""Upload validation: size, extension allowlist, signatures, zip bombs, filenames, hashing."""

import hashlib

import pytest

from app.core.config import Settings
from app.core.errors import PayloadTooLargeError, UnsupportedMediaError
from app.ingestion.archive_safety import (
    MAX_ARCHIVE_ENTRIES,
    UnsafeArchiveError,
    check_docx_archive,
)
from app.ingestion.formats import DocumentFormat
from app.ingestion.upload_reader import read_limited
from app.ingestion.validation import sanitize_filename, validate_upload
from tests.ingestion.documents import make_docx, make_pdf, make_zip


def test_valid_text_upload_is_described(settings: Settings) -> None:
    data = b"hello world"
    upload = validate_upload("notes.TXT", data, settings)
    assert upload.filename == "notes.TXT"
    assert upload.extension == ".txt"
    assert upload.format is DocumentFormat.TEXT
    assert upload.content_type == "text/plain"
    assert upload.size_bytes == len(data)
    assert upload.sha256 == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize(
    ("filename", "data", "expected_format"),
    [
        ("a.pdf", make_pdf([["x"]]), DocumentFormat.PDF),
        ("a.docx", make_docx([("x", None)]), DocumentFormat.DOCX),
        ("a.md", b"# Title", DocumentFormat.MARKDOWN),
        ("a.markdown", b"# Title", DocumentFormat.MARKDOWN),
        ("a.csv", b"a,b\n1,2", DocumentFormat.CSV),
    ],
)
def test_each_supported_format_passes(
    settings: Settings, filename: str, data: bytes, expected_format: DocumentFormat
) -> None:
    assert validate_upload(filename, data, settings).format is expected_format


def test_too_large_rejected(settings: Settings) -> None:
    limited = settings.model_copy(update={"max_upload_bytes": 1024})
    with pytest.raises(PayloadTooLargeError):
        validate_upload("a.txt", b"x" * 1025, limited)


@pytest.mark.parametrize("filename", ["a.exe", "a.html", "noext", "a.pdf.exe", "", None, ".."])
def test_disallowed_extensions_rejected(settings: Settings, filename: str | None) -> None:
    with pytest.raises(UnsupportedMediaError):
        validate_upload(filename, b"content", settings)


def test_extension_must_also_be_enabled_in_settings(settings: Settings) -> None:
    restricted = settings.model_copy(update={"allowed_upload_extensions": [".pdf"]})
    with pytest.raises(UnsupportedMediaError):
        validate_upload("a.txt", b"content", restricted)


def test_empty_file_rejected(settings: Settings) -> None:
    with pytest.raises(UnsupportedMediaError, match="empty"):
        validate_upload("a.txt", b"", settings)


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("fake.pdf", b"not a pdf"),
        ("fake.docx", b"plain text"),
        ("fake.docx", make_zip({"other.xml": b"<x/>"})),
        ("image.txt", b"\x89PNG\r\n\x1a\n\x00\x00binary"),
        ("latin1.txt", "café".encode("latin-1")),
    ],
)
def test_spoofed_signatures_rejected(settings: Settings, filename: str, data: bytes) -> None:
    with pytest.raises(UnsupportedMediaError):
        validate_upload(filename, data, settings)


def test_zip_bomb_rejected_by_compression_ratio() -> None:
    bomb = make_zip({"word/document.xml": b"\x00" * (5 * 1024 * 1024)})
    with pytest.raises(UnsafeArchiveError, match="compression ratio"):
        check_docx_archive(bomb)


def test_zip_with_too_many_entries_rejected() -> None:
    entries = {f"word/part{i}.xml": b"x" for i in range(MAX_ARCHIVE_ENTRIES + 1)}
    entries["word/document.xml"] = b"<x/>"
    with pytest.raises(UnsafeArchiveError, match="too many entries"):
        check_docx_archive(make_zip(entries))


def test_zip_total_uncompressed_size_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.archive_safety.MAX_ARCHIVE_UNCOMPRESSED_BYTES", 10)
    with pytest.raises(UnsafeArchiveError, match="too large"):
        check_docx_archive(make_zip({"word/document.xml": b"<document>abc</document>"}))


def test_corrupt_zip_rejected() -> None:
    with pytest.raises(UnsafeArchiveError, match="corrupt"):
        check_docx_archive(b"PK\x03\x04" + b"\x00" * 50)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("..\\..\\windows\\evil.txt", "evil.txt"),
        ("/abs/path/report.pdf", "report.pdf"),
        ("....//....//x.md", "x.md"),
        (".hidden.txt", "hidden.txt"),
        ("na\x00me\x1f.txt", "name.txt"),
        ("..", ""),
        (None, ""),
    ],
)
def test_sanitize_filename(raw: str | None, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_truncates_but_keeps_extension() -> None:
    name = sanitize_filename("a" * 400 + ".pdf")
    assert len(name) == 255
    assert name.endswith(".pdf")


class _Stream:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self.reads = 0

    async def read(self, size: int = -1) -> bytes:
        self.reads += 1
        chunk, self._data = self._data[:size], self._data[size:]
        return chunk


async def test_read_limited_returns_content_within_limit() -> None:
    assert await read_limited(_Stream(b"abc" * 10), 30) == b"abc" * 10


async def test_read_limited_aborts_early_when_over_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.upload_reader.UPLOAD_READ_CHUNK_BYTES", 10)
    stream = _Stream(b"x" * 1000)
    with pytest.raises(PayloadTooLargeError):
        await read_limited(stream, 25)
    assert stream.reads == 3
