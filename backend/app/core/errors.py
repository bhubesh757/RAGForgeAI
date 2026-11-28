"""Domain error types and the consistent API error envelope.

Services raise :class:`AppError` subclasses; the API layer converts them into::

    {"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}

Internal exceptions are never exposed to clients.
"""

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    """Error payload returned to clients."""

    code: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    """Top-level error response shape for every non-2xx API response."""

    error: ErrorBody


class AppError(Exception):
    """Base class for expected, client-safe errors."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        """Create an error with a client-safe message and optional structured details."""
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    """The resource does not exist or is not visible to the caller."""

    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """The request conflicts with current state (e.g. duplicate email)."""

    status_code = 409
    code = "conflict"


class AuthenticationError(AppError):
    """Missing or invalid credentials."""

    status_code = 401
    code = "unauthenticated"


class PermissionDeniedError(AppError):
    """Authenticated but not allowed."""

    status_code = 403
    code = "forbidden"


class ValidationFailedError(AppError):
    """Domain-level validation failure (beyond request schema validation)."""

    status_code = 422
    code = "validation_failed"


class PayloadTooLargeError(AppError):
    """Uploaded content exceeds configured limits."""

    status_code = 413
    code = "payload_too_large"


class UnsupportedMediaError(AppError):
    """Uploaded file type is not supported or fails signature checks."""

    status_code = 415
    code = "unsupported_media_type"


class ProviderError(AppError):
    """An upstream model/embedding provider failed."""

    status_code = 502
    code = "provider_error"


class ProviderRateLimitedError(ProviderError):
    """An upstream provider rate-limited the request."""

    status_code = 429
    code = "provider_rate_limited"


class ProviderNotConfiguredError(AppError):
    """A provider was requested but its credentials/configuration are missing."""

    status_code = 422
    code = "provider_not_configured"
