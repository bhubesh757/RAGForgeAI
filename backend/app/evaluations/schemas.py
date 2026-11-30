"""Evaluation studio API schemas (docs/v0.4-plan.md, Contract E)."""

import json
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH, RequestModel
from app.pipelines.spec import PipelineSpec

EVALUATOR_VERSION = "v1"
QUESTION_MAX_LENGTH = 4000
ANSWER_MAX_LENGTH = 20000
SOURCE_MAX_LENGTH = 500
MAX_EXPECTED_SOURCES = 50
MAX_IMPORT_CASES = 500
MAX_DATASET_CASES = 2000
DEFAULT_TOP_K = 5
MAX_TOP_K = 50
METADATA_MAX_BYTES = 10_000


def _clean_sources(sources: list[str]) -> list[str]:
    """Trim, drop blanks and case-insensitive duplicates (first spelling wins)."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for source in sources:
        name = source.strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            cleaned.append(name)
    return cleaned


def _check_metadata(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is not None and len(json.dumps(value, default=str)) > METADATA_MAX_BYTES:
        raise ValueError(f"Metadata must be at most {METADATA_MAX_BYTES} bytes as JSON")
    return value


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    return value if value.strip() else None


# ----------------------------------------------------------------------------- datasets
class DatasetCreate(RequestModel):
    """Create a dataset."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()


class DatasetUpdate(RequestModel):
    """Partial update of a dataset."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip() if value is not None else None


class DatasetOut(BaseModel):
    """A dataset with its case count."""

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str
    case_count: int
    created_at: datetime
    updated_at: datetime


class DatasetList(BaseModel):
    """List wrapper."""

    items: list[DatasetOut]


# -------------------------------------------------------------------------------- cases
class CaseInput(RequestModel):
    """One case as created, imported or exported (``EvalCaseInput``)."""

    question: str = Field(min_length=1, max_length=QUESTION_MAX_LENGTH)
    expected_answer: str | None = Field(default=None, max_length=ANSWER_MAX_LENGTH)
    expected_sources: list[Annotated[str, Field(max_length=SOURCE_MAX_LENGTH)]] = Field(
        default_factory=list, max_length=MAX_EXPECTED_SOURCES
    )
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("question")
    @classmethod
    def _question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question must not be blank")
        return value.strip()

    @field_validator("expected_answer")
    @classmethod
    def _answer(cls, value: str | None) -> str | None:
        return _blank_to_none(value)

    @field_validator("expected_sources")
    @classmethod
    def _sources(cls, value: list[str]) -> list[str]:
        return _clean_sources(value)

    @field_validator("metadata")
    @classmethod
    def _metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _check_metadata(value) or {}


class CaseUpdate(RequestModel):
    """Partial update of a case (``expected_answer: null`` clears it)."""

    question: str | None = Field(default=None, min_length=1, max_length=QUESTION_MAX_LENGTH)
    expected_answer: str | None = Field(default=None, max_length=ANSWER_MAX_LENGTH)
    expected_sources: list[Annotated[str, Field(max_length=SOURCE_MAX_LENGTH)]] | None = Field(
        default=None, max_length=MAX_EXPECTED_SOURCES
    )
    metadata: dict[str, Any] | None = None
    position: int | None = Field(default=None, ge=0)

    @field_validator("question")
    @classmethod
    def _question(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Question must not be blank")
        return value.strip() if value is not None else None

    @field_validator("expected_answer")
    @classmethod
    def _answer(cls, value: str | None) -> str | None:
        return _blank_to_none(value)

    @field_validator("expected_sources")
    @classmethod
    def _sources(cls, value: list[str] | None) -> list[str] | None:
        return _clean_sources(value) if value is not None else None

    @field_validator("metadata")
    @classmethod
    def _metadata(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _check_metadata(value)


class CaseOut(BaseModel):
    """A dataset case (``EvalCase``)."""

    id: uuid.UUID
    dataset_id: uuid.UUID
    position: int
    question: str
    expected_answer: str | None
    expected_sources: list[str]
    metadata: dict[str, Any]


class CaseList(BaseModel):
    """List wrapper."""

    items: list[CaseOut]


class ImportRequest(RequestModel):
    """Bulk import (appends unless ``replace``)."""

    cases: list[CaseInput] = Field(max_length=MAX_IMPORT_CASES)
    replace: bool = False


class ImportResult(BaseModel):
    """Number of cases imported."""

    imported: int


class DatasetExport(BaseModel):
    """A dataset as a portable document (re-importable)."""

    name: str
    description: str
    cases: list[CaseInput]


# --------------------------------------------------------------------------------- runs
class FlowTarget(RequestModel):
    """Evaluate a saved flow version (latest when ``version`` is omitted)."""

    kind: Literal["flow"]
    flow_id: uuid.UUID
    version: int | None = Field(default=None, ge=1)


class PipelineTarget(RequestModel):
    """Evaluate a code pipeline (saved or inline spec) against a knowledge base."""

    kind: Literal["pipeline"]
    pipeline_id: uuid.UUID | None = None
    spec: PipelineSpec | None = None
    knowledge_base_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "PipelineTarget":
        if (self.pipeline_id is None) == (self.spec is None):
            raise ValueError("Provide exactly one of pipeline_id or spec")
        return self


EvalTarget = Annotated[FlowTarget | PipelineTarget, Field(discriminator="kind")]


class EvalConfig(RequestModel):
    """Run options: ``top_k`` is the retrieval-metric cutoff; ``judge`` adds LLM-judge metrics."""

    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=MAX_TOP_K)
    judge: bool = False


class EvalRunCreate(RequestModel):
    """Start an evaluation run."""

    dataset_id: uuid.UUID
    target: EvalTarget
    config: EvalConfig = Field(default_factory=EvalConfig)


class ErrorInfo(BaseModel):
    """A client-safe error."""

    code: str
    message: str


class MetricValue(BaseModel):
    """A metric value in [0, 1], or ``value: null`` with the evaluator error."""

    value: float | None
    error: str | None = None


class MetricSummary(BaseModel):
    """Aggregate of one metric over the cases that have it."""

    mean: float | None
    count: int
    errors: int


class EvalSummary(BaseModel):
    """Aggregates of a finished (or cancelled) run."""

    metrics: dict[str, MetricSummary]
    cases_succeeded: int
    cases_failed: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None


class EvalRunOut(BaseModel):
    """An evaluation run (``EvalRun``)."""

    id: uuid.UUID
    project_id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str
    target: dict[str, Any]
    target_label: str
    config: dict[str, Any]
    evaluator_version: str
    status: str
    total: int
    completed: int
    failed: int
    summary: EvalSummary | None
    error: ErrorInfo | None
    rerun_of: uuid.UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class EvalRunList(BaseModel):
    """List wrapper."""

    items: list[EvalRunOut]


class RetrievedSource(BaseModel):
    """A retrieved chunk reference."""

    filename: str
    chunk_index: int
    score: float


class EvalResultOut(BaseModel):
    """One case's result (``EvalResult``)."""

    id: uuid.UUID
    case_id: uuid.UUID | None
    position: int
    question: str
    expected_answer: str | None
    expected_sources: list[str]
    status: str
    answer: str | None
    retrieved: list[RetrievedSource]
    metrics: dict[str, MetricValue]
    run_id: uuid.UUID | None
    duration_ms: float | None
    error: ErrorInfo | None


class EvalResultList(BaseModel):
    """List wrapper."""

    items: list[EvalResultOut]
