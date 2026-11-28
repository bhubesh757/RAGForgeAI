"""Shared API schema helpers and field limits mirroring database column sizes."""

from pydantic import BaseModel, ConfigDict

NAME_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 5000
EMAIL_MAX_LENGTH = 320


class ApiModel(BaseModel):
    """Base for response models built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class RequestModel(BaseModel):
    """Base for request bodies; unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")
