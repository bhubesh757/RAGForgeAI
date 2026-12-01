"""Project API schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH, ApiModel, RequestModel
from app.runs.schemas import RunSummary


def _require_non_blank(value: str | None) -> str | None:
    if value is not None and not value.strip():
        raise ValueError("must not be blank")
    return value.strip() if value is not None else None


class ProjectCreate(RequestModel):
    """Create-project payload."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str) -> str:
        return _require_non_blank(value) or value


class ProjectUpdate(RequestModel):
    """Partial project update."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str | None) -> str | None:
        return _require_non_blank(value)


class ProjectOut(ApiModel):
    """Public project representation."""

    id: uuid.UUID
    name: str
    description: str
    created_at: datetime
    updated_at: datetime


class ProjectList(BaseModel):
    """List wrapper for projects."""

    items: list[ProjectOut]


class ProjectCounts(BaseModel):
    """Resource counts shown on the project overview."""

    knowledge_bases: int
    documents: int
    flows: int
    runs: int


class Onboarding(BaseModel):
    """Getting-started checklist, computed from existing rows (nothing is stored)."""

    documents_indexed: bool
    playground_asked: bool
    flow_run: bool
    evaluation_run: bool
    deployment_created: bool
    share_enabled: bool


class ProjectOverview(BaseModel):
    """Project dashboard payload."""

    project: ProjectOut
    counts: ProjectCounts
    recent_runs: list[RunSummary]
    onboarding: Onboarding
