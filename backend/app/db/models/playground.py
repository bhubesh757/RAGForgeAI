"""Playground conversation sessions and messages."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PlaygroundSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A playground conversation bound to a project (and optionally a knowledge base)."""

    __tablename__ = "playground_sessions"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    knowledge_base_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True
    )


class PlaygroundMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user question or assistant answer. Assistant messages link to their run."""

    __tablename__ = "playground_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("playground_sessions.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    feedback: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
