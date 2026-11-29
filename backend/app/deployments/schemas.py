"""Deployment request/response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.api.schemas import NAME_MAX_LENGTH, RequestModel
from app.db.models import DeploymentStatus

SLUG_PATTERN = r"^[a-z0-9-]{3,48}$"


class DeploymentCreate(RequestModel):
    """Publish a flow version; pins the latest version when ``flow_version_id`` is omitted."""

    flow_id: uuid.UUID
    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)
    flow_version_id: uuid.UUID | None = None


class DeploymentUpdate(RequestModel):
    """Pause/resume, re-pin a version of the same flow, or rename."""

    status: DeploymentStatus | None = None
    flow_version_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)


class DeploymentOut(BaseModel):
    """A deployment with its public invoke URL."""

    id: uuid.UUID
    name: str
    slug: str
    flow_id: uuid.UUID
    flow_version_id: uuid.UUID
    flow_version_number: int
    status: DeploymentStatus
    invoke_url: str
    created_at: datetime
    updated_at: datetime
    last_invoked_at: datetime | None
    invocation_count: int


class DeploymentList(BaseModel):
    """List wrapper for deployments."""

    items: list[DeploymentOut]


class InvokeRequest(RequestModel):
    """Inputs keyed by Input node id or Input node name."""

    inputs: dict[str, Any] = Field(default_factory=dict)


class InvokeError(BaseModel):
    """Sanitized run error."""

    code: str
    message: str


class InvokeResponse(BaseModel):
    """Result of a synchronous invocation (the run is also listed in Runs)."""

    run_id: uuid.UUID
    status: str
    outputs: dict[str, Any] | None
    error: InvokeError | None = None
