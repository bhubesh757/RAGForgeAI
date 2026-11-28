"""Zip-container checks for DOCX uploads (structure + zip-bomb guards).

Limits are evaluated from the central directory before anything is decompressed.
Declared sizes cannot be used to smuggle more data: :mod:`zipfile` stops reading an entry
at its declared uncompressed size and verifies the CRC.
"""

import io
import zipfile

ZIP_SIGNATURE = b"PK\x03\x04"
DOCX_MAIN_PART = "word/document.xml"
MAX_ARCHIVE_ENTRIES = 2000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_ENTRY_COMPRESSION_RATIO = 200
_MIN_COMPRESSED_SIZE_FOR_RATIO = 1


class UnsafeArchiveError(ValueError):
    """The archive is malformed, not a DOCX, or exceeds safety limits."""


def check_docx_archive(data: bytes) -> None:
    """Validate that ``data`` is a safe DOCX zip container or raise UnsafeArchiveError."""
    if not data.startswith(ZIP_SIGNATURE):
        raise UnsafeArchiveError("File is not a valid DOCX (missing zip signature)")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        raise UnsafeArchiveError("File is not a valid DOCX (corrupt zip container)") from None
    if len(entries) > MAX_ARCHIVE_ENTRIES:
        raise UnsafeArchiveError("DOCX archive contains too many entries")
    if not any(entry.filename == DOCX_MAIN_PART for entry in entries):
        raise UnsafeArchiveError("File is not a valid DOCX (missing word/document.xml)")
    total_uncompressed = 0
    for entry in entries:
        total_uncompressed += entry.file_size
        compressed = max(entry.compress_size, _MIN_COMPRESSED_SIZE_FOR_RATIO)
        if entry.file_size / compressed > MAX_ENTRY_COMPRESSION_RATIO:
            raise UnsafeArchiveError("DOCX archive has a suspicious compression ratio")
    if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
        raise UnsafeArchiveError("DOCX archive is too large when uncompressed")
