"""Secret manager API schemas. Values are accepted on write and never serialized back."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.api.schemas import DESCRIPTION_MAX_LENGTH, ApiModel, RequestModel

SECRET_NAME_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
NAME_RULE_TEXT = (
    "Secret names must start with an uppercase letter and use only A-Z, 0-9 and _ "
    "(at most 64 characters)"
)
# Upper bound only for the schema; the configurable limit is enforced in the service.
SECRET_VALUE_SCHEMA_MAX_CHARS = 100_000


def is_valid_secret_name(name: str) -> bool:
    """True when ``name`` is a legal secret name."""
    return bool(SECRET_NAME_PATTERN.fullmatch(name))


class SecretCreate(RequestModel):
    """Create a secret."""

    name: str
    value: str = Field(min_length=1, max_length=SECRET_VALUE_SCHEMA_MAX_CHARS, repr=False)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        if not is_valid_secret_name(value):
            raise ValueError(NAME_RULE_TEXT)
        return value


class SecretUpdate(RequestModel):
    """Rotate the value and/or change the description."""

    value: str | None = Field(
        default=None, min_length=1, max_length=SECRET_VALUE_SCHEMA_MAX_CHARS, repr=False
    )
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)


class SecretOut(ApiModel):
    """A secret's metadata (never its value)."""

    id: uuid.UUID
    name: str
    description: str
    preview: str
    created_at: datetime
    updated_at: datetime
    last_used_at: datetime | None


class SecretList(BaseModel):
    """List wrapper for secrets."""

    items: list[SecretOut]
