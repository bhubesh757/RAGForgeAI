"""Flow API schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH, ApiModel, RequestModel
from app.flows.schema import FlowGraph
from app.nodes.contract import ValidationIssue


class FlowCreate(RequestModel):
    """Create-flow payload (graph defaults to empty)."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)
    graph: FlowGraph = FlowGraph()


class FlowUpdate(RequestModel):
    """Draft save: any subset of name/description/graph."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)
    graph: FlowGraph | None = None


class FlowOut(ApiModel):
    """A flow with its draft graph."""

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str
    graph: FlowGraph
    latest_version: int
    created_at: datetime
    updated_at: datetime


class FlowSummary(BaseModel):
    """Flow list item."""

    id: uuid.UUID
    name: str
    description: str
    latest_version: int
    node_count: int
    updated_at: datetime


class FlowSummaryList(BaseModel):
    """List wrapper for flows."""

    items: list[FlowSummary]


class ValidateRequest(RequestModel):
    """Validate the given graph, or the saved draft when omitted."""

    graph: FlowGraph | None = None


class ValidationResult(BaseModel):
    """Validation verdict; ``valid`` is False when any issue is an error."""

    valid: bool
    issues: list[ValidationIssue]


class VersionCreate(RequestModel):
    """Snapshot the current draft."""

    note: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)


class FlowVersionOut(ApiModel):
    """An immutable flow snapshot."""

    id: uuid.UUID
    flow_id: uuid.UUID
    version: int
    graph: FlowGraph
    note: str
    created_by: uuid.UUID | None
    created_at: datetime


class FlowVersionList(BaseModel):
    """List wrapper for versions (newest first)."""

    items: list[FlowVersionOut]


class FlowRunRequest(RequestModel):
    """Start a run from the draft (default) or a specific version."""

    inputs: dict[str, str] = Field(default_factory=dict)
    version: int | None = Field(default=None, ge=1)
