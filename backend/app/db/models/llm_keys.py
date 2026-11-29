"""Personal (per-user) LLM provider API keys, encrypted at rest."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, LargeBinary, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.models.secrets import SECRET_PREVIEW_MAX_LENGTH

LLM_KEY_LABEL_MAX_LENGTH = 100


class UserLlmKey(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's own provider key; usable by projects of the user's organization."""

    __tablename__ = "user_llm_keys"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(50))
    label: Mapped[str] = mapped_column(String(LLM_KEY_LABEL_MAX_LENGTH))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger, default=1)
    preview: Mapped[str] = mapped_column(String(SECRET_PREVIEW_MAX_LENGTH), default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
