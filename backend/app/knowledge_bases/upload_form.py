"""Multipart extraction for document uploads with early size rejection.

Requests whose declared ``Content-Length`` already exceeds the upload limit are rejected
before the body is parsed. The file stream itself is then read with a hard byte limit.
"""

from dataclasses import dataclass

from starlette.datastructures import UploadFile
from starlette.requests import Request

from app.core.config import Settings
from app.core.errors import PayloadTooLargeError, ValidationFailedError
from app.ingestion.upload_reader import read_limited

UPLOAD_FIELD_NAME = "file"
MULTIPART_OVERHEAD_ALLOWANCE_BYTES = 64 * 1024
MAX_UPLOAD_FILES = 1
MAX_UPLOAD_FORM_FIELDS = 10
_CONTENT_LENGTH_HEADER = "content-length"


@dataclass(frozen=True)
class ReceivedUpload:
    """The uploaded file's client-supplied name and its (size-limited) bytes."""

    filename: str | None
    data: bytes


async def extract_upload(request: Request, settings: Settings) -> ReceivedUpload:
    """Read the ``file`` part (bounded by ``settings.max_upload_bytes``) or raise."""
    declared = request.headers.get(_CONTENT_LENGTH_HEADER)
    limit = settings.max_upload_bytes + MULTIPART_OVERHEAD_ALLOWANCE_BYTES
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise PayloadTooLargeError(
            f"File exceeds the {settings.max_upload_bytes} byte upload limit",
            details={"max_upload_bytes": settings.max_upload_bytes},
        )
    form = await request.form(max_files=MAX_UPLOAD_FILES, max_fields=MAX_UPLOAD_FORM_FIELDS)
    try:
        upload = form.get(UPLOAD_FIELD_NAME)
        if not isinstance(upload, UploadFile):
            raise ValidationFailedError(
                f"Multipart field '{UPLOAD_FIELD_NAME}' with a file is required"
            )
        data = await read_limited(upload, settings.max_upload_bytes)
        return ReceivedUpload(filename=upload.filename, data=data)
    finally:
        await form.close()
