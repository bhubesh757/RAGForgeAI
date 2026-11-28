"""Bounded reading of an uploaded file stream."""

from typing import Protocol

from app.core.errors import PayloadTooLargeError

UPLOAD_READ_CHUNK_BYTES = 1024 * 1024


class AsyncReadable(Protocol):
    """Anything with an async ``read(size)`` (e.g. Starlette ``UploadFile``)."""

    async def read(self, size: int = -1) -> bytes:
        """Read up to ``size`` bytes."""
        ...


async def read_limited(source: AsyncReadable, max_bytes: int) -> bytes:
    """Read ``source`` in chunks, aborting as soon as more than ``max_bytes`` arrive."""
    parts: list[bytes] = []
    total = 0
    while chunk := await source.read(UPLOAD_READ_CHUNK_BYTES):
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError(
                f"File exceeds the {max_bytes} byte upload limit",
                details={"max_upload_bytes": max_bytes},
            )
        parts.append(chunk)
    return b"".join(parts)
