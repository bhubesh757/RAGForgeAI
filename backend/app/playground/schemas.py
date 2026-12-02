"""Playground API schemas."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.api.schemas import NAME_MAX_LENGTH, ApiModel, RequestModel
from app.nodes.values import CitationSource
from app.public_chat.grounding import Grounding
from app.runs.schemas import RunOut

DEFAULT_SESSION_TITLE = "New session"


class PlaygroundConfig(RequestModel):
    """Per-question RAG settings; omitted values fall back to node/config defaults."""

    top_k: int | None = Field(default=None, ge=1)
    score_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    metadata_filter: dict[str, Any] | None = None
    system_prompt: str | None = None
    prompt_template: str | None = None
    llm_provider: str | None = None
    credential: str | None = Field(
        default=None,
        pattern=r"^([A-Z][A-Z0-9_]{0,63}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$",
        description="Personal API key id (UUID) or project secret name; omit for automatic",
    )
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
    no_answer_behavior: Literal["refuse", "answer_anyway"] | None = None


class SessionCreate(RequestModel):
    """Create-session payload."""

    title: str | None = Field(default=None, max_length=NAME_MAX_LENGTH)
    knowledge_base_id: uuid.UUID | None = None


class SessionOut(ApiModel):
    """A playground session."""

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    knowledge_base_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class SessionList(BaseModel):
    """List wrapper for sessions."""

    items: list[SessionOut]


class MessageCreate(RequestModel):
    """Ask a question in a session."""

    question: str = Field(min_length=1)
    knowledge_base_id: uuid.UUID
    config: PlaygroundConfig = PlaygroundConfig()


class PlaygroundCitation(CitationSource):
    """A citation plus the page URL when the document came from a website source (v0.5)."""

    source_url: str | None = None


_MESSAGE_FIELDS = (
    "id",
    "role",
    "content",
    "status",
    "run_id",
    "citations",
    "feedback",
    "created_at",
)
_GROUNDING_KEY = "grounding"


class MessageOut(ApiModel):
    """A user or assistant message (``grounding``: lexical badge for completed answers)."""

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["pending", "complete", "failed"]
    run_id: uuid.UUID | None
    citations: list[PlaygroundCitation]
    config: dict[str, Any]
    feedback: int | None
    created_at: datetime
    grounding: Grounding | None = None

    @model_validator(mode="before")
    @classmethod
    def _split_grounding(cls, data: Any) -> Any:
        """The badge is stored inside ``config``; expose it as its own field."""
        if isinstance(data, dict):
            return data
        config = dict(getattr(data, "config", None) or {})
        grounding = config.pop(_GROUNDING_KEY, None)
        return {
            **{name: getattr(data, name) for name in _MESSAGE_FIELDS},
            "config": config,
            "grounding": grounding,
        }


class MessageList(BaseModel):
    """List wrapper for messages (oldest first)."""

    items: list[MessageOut]


class AskResponse(BaseModel):
    """Result of posting a question: both messages and the run to follow."""

    user_message: MessageOut
    assistant_message: MessageOut
    run: RunOut


class FeedbackCreate(RequestModel):
    """Thumbs up/down on an assistant message."""

    rating: Literal[1, -1]
