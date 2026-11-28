"""Upload validation: safe filename, extension allowlist, file signatures, hashing.

The client-supplied filename is display-only: it is reduced to a safe basename and is
never used to build a storage path. The content type is derived server-side from the
validated format, never taken from the client.
"""

import hashlib
import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath

from app.core.config import Settings
from app.core.errors import PayloadTooLargeError, UnsupportedMediaError
from app.ingestion.archive_safety import UnsafeArchiveError, check_docx_archive
from app.ingestion.formats import (
    EXTENSION_FORMATS,
    FORMAT_CONTENT_TYPES,
    TEXT_FORMATS,
    DocumentFormat,
)
from app.ingestion.text_decoding import TextDecodingError, decode_text

PDF_SIGNATURE = b"%PDF-"
PDF_SIGNATURE_SEARCH_BYTES = 1024
MAX_FILENAME_CHARS = 255
_CONTROL_CATEGORY_PREFIX = "C"
_PATH_SEPARATORS = ("\\", "/")
_HIDDEN_FILE_PREFIX = "."


@dataclass(frozen=True)
class ValidatedUpload:
    """An upload that passed every check."""

    filename: str
    extension: str
    format: DocumentFormat
    content_type: str
    size_bytes: int
    sha256: str


def sanitize_filename(raw: str | None) -> str:
    """Reduce a client filename to a safe display basename.

    Path components, control characters and leading dots are removed; the result may be
    empty (and is then rejected for lacking an extension).
    """
    name = raw or ""
    for separator in _PATH_SEPARATORS:
        name = name.rsplit(separator, 1)[-1]
    name = "".join(
        char for char in name if not unicodedata.category(char).startswith(_CONTROL_CATEGORY_PREFIX)
    ).strip()
    name = name.lstrip(_HIDDEN_FILE_PREFIX)
    if len(name) > MAX_FILENAME_CHARS:
        suffix = PurePosixPath(name).suffix
        name = name[: MAX_FILENAME_CHARS - len(suffix)] + suffix
    return name


def _check_signature(document_format: DocumentFormat, data: bytes) -> None:
    """Verify the content matches the claimed format."""
    if document_format is DocumentFormat.PDF:
        if PDF_SIGNATURE not in data[:PDF_SIGNATURE_SEARCH_BYTES]:
            raise UnsupportedMediaError("File content is not a PDF (missing %PDF- signature)")
    elif document_format is DocumentFormat.DOCX:
        try:
            check_docx_archive(data)
        except UnsafeArchiveError as exc:
            raise UnsupportedMediaError(str(exc)) from None
    elif document_format in TEXT_FORMATS:
        try:
            decode_text(data)
        except TextDecodingError as exc:
            raise UnsupportedMediaError(str(exc)) from None


def validate_upload(raw_filename: str | None, data: bytes, settings: Settings) -> ValidatedUpload:
    """Validate an upload's name, size and content.

    Raises:
        PayloadTooLargeError: content exceeds ``settings.max_upload_bytes``.
        UnsupportedMediaError: empty file, disallowed extension or signature mismatch.
    """
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLargeError(
            f"File exceeds the {settings.max_upload_bytes} byte upload limit",
            details={"max_upload_bytes": settings.max_upload_bytes},
        )
    filename = sanitize_filename(raw_filename)
    extension = PurePosixPath(filename).suffix.lower()
    allowed = [ext.lower() for ext in settings.allowed_upload_extensions]
    document_format = EXTENSION_FORMATS.get(extension)
    if not extension or extension not in allowed or document_format is None:
        raise UnsupportedMediaError(
            "File type is not supported", details={"allowed_extensions": allowed}
        )
    if not data:
        raise UnsupportedMediaError("File is empty")
    _check_signature(document_format, data)
    return ValidatedUpload(
        filename=filename,
        extension=extension,
        format=document_format,
        content_type=FORMAT_CONTENT_TYPES[document_format],
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
