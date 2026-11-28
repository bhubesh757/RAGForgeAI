"""Request/response schemas for authentication endpoints."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.api.schemas import EMAIL_MAX_LENGTH, NAME_MAX_LENGTH, ApiModel, RequestModel


def _normalize_email(value: str) -> str:
    return value.strip().lower()


class RegisterRequest(RequestModel):
    """Self-service registration payload."""

    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    password: str
    display_name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("display_name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name must not be blank")
        return stripped


class LoginRequest(RequestModel):
    """Login payload. The email is not format-validated so every failure is uniform."""

    email: str = Field(max_length=EMAIL_MAX_LENGTH)
    password: str

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return _normalize_email(value)


class UserOut(ApiModel):
    """Public user representation."""

    id: uuid.UUID
    email: str
    display_name: str
    organization_id: uuid.UUID
    created_at: datetime


class TokenResponse(ApiModel):
    """Access token issued on register/login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (OAuth2 token type, not a secret)
    user: UserOut
