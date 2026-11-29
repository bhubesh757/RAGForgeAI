"""Deployments: a pinned flow version published as an authenticated HTTP endpoint."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DeploymentStatus(StrEnum):
    """Whether a deployment accepts invocations."""

    ACTIVE = "active"
    PAUSED = "paused"


class Deployment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A flow version reachable at ``/public/deployments/{slug}/invoke``."""

    __tablename__ = "deployments"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    flow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("flows.id", ondelete="CASCADE"), index=True
    )
    flow_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("flow_versions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(48), unique=True)
    status: Mapped[DeploymentStatus] = mapped_column(String(20), default=DeploymentStatus.ACTIVE)
    invocation_count: Mapped[int] = mapped_column(Integer, default=0)
    last_invoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
