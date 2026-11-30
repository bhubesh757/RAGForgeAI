"""Evaluation studio: datasets of test cases, evaluation runs and per-case results."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class EvalRunStatus(StrEnum):
    """Evaluation run lifecycle."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EvalResultStatus(StrEnum):
    """Outcome of executing one case (metric values do not change it)."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EvalDataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A named set of test cases, unique by name within a project."""

    __tablename__ = "eval_datasets"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class EvalCase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One question with optional expected answer and expected source filenames."""

    __tablename__ = "eval_cases"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_datasets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_sources: Mapped[list[str]] = mapped_column(JSONB, default=list)
    case_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)


class EvalRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One evaluation of a dataset against a target (flow version or code pipeline).

    ``snapshot`` freezes what is executed (the cases and the resolved target) so editing
    the dataset or the pipeline while the run is queued does not change it.
    """

    __tablename__ = "eval_runs"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_datasets.id", ondelete="CASCADE"), index=True
    )
    target: Mapped[dict[str, Any]] = mapped_column(JSONB)
    target_label: Mapped[str] = mapped_column(String(300))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    evaluator_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[EvalRunStatus] = mapped_column(String(20), default=EvalRunStatus.QUEUED)
    total: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    rerun_of: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvalResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The outcome and metrics of one case within an evaluation run.

    ``ordinal`` is the case's index in the run snapshot (unique per run, so a resumed job
    never records a case twice); ``position`` is the case's position in the dataset.
    """

    __tablename__ = "eval_results"
    __table_args__ = (UniqueConstraint("eval_run_id", "ordinal"),)

    eval_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("eval_cases.id", ondelete="SET NULL"), nullable=True
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_sources: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[EvalResultStatus] = mapped_column(String(20))
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
