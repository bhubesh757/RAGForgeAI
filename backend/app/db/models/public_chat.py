"""Public chat (v0.5): per-deployment share config, conversations and their messages."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ChatChannel(StrEnum):
    """Where a deployment conversation comes from."""

    SHARE = "share"  # hosted chat page / widget (no auth, public_id)
    API = "api"  # POST /public/deployments/{slug}/chat with an API key


class ChatRole(StrEnum):
    """Author of a conversation message."""

    USER = "user"
    ASSISTANT = "assistant"


class DeploymentShare(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Public chat settings of one deployment; ``public_id`` is the rotatable public handle."""

    __tablename__ = "deployment_shares"

    deployment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deployments.id", ondelete="CASCADE"), unique=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    public_id: Mapped[str] = mapped_column(String(32), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(80))
    welcome_message: Mapped[str] = mapped_column(String(500), default="")
    starter_questions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    accent_color: Mapped[str] = mapped_column(String(7))
    rate_limit_per_min: Mapped[int] = mapped_column(Integer)
    daily_message_cap: Mapped[int] = mapped_column(Integer)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Conversation(UUIDPrimaryKeyMixin, Base):
    """A server-stored chat with a deployment (its turns feed the flow's ``history``)."""

    __tablename__ = "deployment_conversations"
    __table_args__ = (
        Index("ix_deployment_conversations_deployment_last", "deployment_id", "last_message_at"),
    )

    deployment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deployments.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[ChatChannel] = mapped_column(String(16))
    share_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deployment_shares.id", ondelete="CASCADE"), nullable=True, index=True
    )
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True
    )
    external_user: Mapped[str | None] = mapped_column(String(128), nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConversationMessage(UUIDPrimaryKeyMixin, Base):
    """One user or assistant turn of a conversation."""

    __tablename__ = "deployment_messages"
    __table_args__ = (
        Index("ix_deployment_messages_conversation_created", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deployment_conversations.id", ondelete="CASCADE")
    )
    role: Mapped[ChatRole] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    grounding: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    feedback: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
