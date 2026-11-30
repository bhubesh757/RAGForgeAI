"""Code pipeline API schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH, ApiModel, RequestModel
from app.nodes.values import CitationSource
from app.pipelines.spec import PipelinePreset, PipelineSpec

QUESTION_MAX_LENGTH = 4000


class PipelineCreate(RequestModel):
    """Save a pipeline spec under a name."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)
    spec: PipelineSpec = Field(default_factory=PipelineSpec)
    knowledge_base_id: uuid.UUID | None = None


class PipelineUpdate(RequestModel):
    """Partial update."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)
    spec: PipelineSpec | None = None
    knowledge_base_id: uuid.UUID | None = None


class FlowFromPipeline(RequestModel):
    """Optional name for the flow created from a pipeline."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)


class PipelineOut(ApiModel):
    """A saved pipeline."""

    id: uuid.UUID
    name: str
    description: str
    spec: PipelineSpec
    knowledge_base_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class PipelineList(BaseModel):
    """List wrapper."""

    items: list[PipelineOut]


class PresetList(BaseModel):
    """List wrapper for presets."""

    items: list[PipelinePreset]


class CompileRequest(RequestModel):
    """Spec to compile into a topology and Python source."""

    spec: PipelineSpec = Field(default_factory=PipelineSpec)
    title: str = Field(default="RAGForge code pipeline", max_length=NAME_MAX_LENGTH)


class TopologyNode(BaseModel):
    """A LangGraph node with UI metadata."""

    id: str
    label: str
    technique: str
    description: str
    kind: str


class TopologyEdge(BaseModel):
    """A LangGraph edge (``conditional`` edges carry the route label)."""

    source: str
    target: str
    conditional: bool
    label: str | None = None


class Topology(BaseModel):
    """The compiled graph with a column/row layout."""

    nodes: list[TopologyNode]
    edges: list[TopologyEdge]
    layout: dict[str, dict[str, int]]


class CompileResponse(BaseModel):
    """Topology plus the exported standalone script."""

    topology: Topology
    code: str


class PipelineRunRequest(RequestModel):
    """Run a spec (or a saved pipeline's spec when ``spec`` is omitted)."""

    question: str = Field(min_length=1, max_length=QUESTION_MAX_LENGTH)
    knowledge_base_id: uuid.UUID | None = None
    spec: PipelineSpec | None = None
    pipeline_id: uuid.UUID | None = None


class ContextDocument(BaseModel):
    """A chunk given to the LLM."""

    chunk_id: str
    document_id: str
    document_name: str
    chunk_index: int
    score: float
    found_by: list[str]
    excerpt: str


class PipelineRunResult(BaseModel):
    """Final answer plus the per-stage trace."""

    answer: str
    citations: list[CitationSource]
    documents: list[ContextDocument]
    queries: list[str]
    rewrites: int
    groundedness: float | None
    grounded: bool | None
    provider: str
    model: str
    finish_reason: str | None
    duration_ms: float
    trace: list[dict[str, Any]]
