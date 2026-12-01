"""Public chat and conversation schemas (Contract P)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.api.schemas import RequestModel
from app.public_chat.grounding import Grounding

TITLE_MAX = 80
WELCOME_MAX = 500
STARTERS_MAX = 4
STARTER_MAX_CHARS = 120
MESSAGE_MAX_CHARS = 2000
EXTERNAL_USER_MAX = 128
SNIPPET_MAX_CHARS = 300
ACCENT_PATTERN = r"^#[0-9a-fA-F]{6}$"
MIN_RATE = 1
MAX_RATE = 60
MIN_CAP = 1
MAX_CAP = 2000

Starter = Annotated[str, Field(min_length=1, max_length=STARTER_MAX_CHARS)]


# ------------------------------------------------------------------------- owner: share
class ShareUpdate(RequestModel):
    """Create (first PUT) or update the share settings of a deployment."""

    enabled: bool | None = None
    title: str | None = Field(default=None, min_length=1, max_length=TITLE_MAX)
    welcome_message: str | None = Field(default=None, max_length=WELCOME_MAX)
    starter_questions: list[Starter] | None = Field(default=None, max_length=STARTERS_MAX)
    accent_color: str | None = Field(default=None, pattern=ACCENT_PATTERN)
    rate_limit_per_min: int | None = Field(default=None, ge=MIN_RATE, le=MAX_RATE)
    daily_message_cap: int | None = Field(default=None, ge=MIN_CAP, le=MAX_CAP)

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("title must not be blank")
        return value.strip() if value is not None else None

    @field_validator("starter_questions")
    @classmethod
    def _strip_starters(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        starters = [item.strip() for item in value]
        if any(not item for item in starters):
            raise ValueError("starter questions must not be blank")
        return starters


class UsageToday(BaseModel):
    """Public messages counted today (UTC) against the daily cap."""

    messages: int
    cap: int


class ShareOut(BaseModel):
    """Share settings; the frontend builds the share URL and snippet from ``public_id``."""

    deployment_id: uuid.UUID
    public_id: str
    enabled: bool
    title: str
    welcome_message: str
    starter_questions: list[str]
    accent_color: str
    rate_limit_per_min: int
    daily_message_cap: int
    usage_today: UsageToday
    rotated_at: datetime | None
    updated_at: datetime


# ------------------------------------------------------------------ messages & citations
class Citation(BaseModel):
    """A numbered source of an answer (no internal ids, chunk text capped)."""

    n: int
    title: str
    source_url: str | None = None
    snippet: str


class ErrorInfo(BaseModel):
    """Client-safe failure (never a trace, prompt, path or secret)."""

    code: str
    message: str


class Msg(BaseModel):
    """One conversation message as the owner sees it."""

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    grounding: Grounding | None
    feedback: int | None
    run_id: uuid.UUID | None
    created_at: datetime


class PublicMsg(BaseModel):
    """One conversation message as the public chat page sees it (no run id or feedback)."""

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    grounding: Grounding | None
    created_at: datetime


class ConversationSummary(BaseModel):
    """A conversation in the owner's list."""

    id: uuid.UUID
    channel: Literal["share", "api"]
    external_user: str | None
    message_count: int
    preview: str
    created_at: datetime
    last_message_at: datetime


class ConversationList(BaseModel):
    """A page of conversations (newest activity first) and the total count."""

    items: list[ConversationSummary]
    total: int


class ConversationDetail(BaseModel):
    """A conversation with all its messages (oldest first)."""

    conversation: ConversationSummary
    messages: list[Msg]


class PublicConversation(BaseModel):
    """Messages of a public conversation, to restore the chat after a reload."""

    conversation_id: uuid.UUID
    messages: list[PublicMsg]


# ---------------------------------------------------------------------------- public chat
class PublicShareInfo(BaseModel):
    """Branding of a public chat page."""

    title: str
    welcome_message: str
    starter_questions: list[str]
    accent_color: str


class ChatRequest(RequestModel):
    """A visitor's message (``conversation_id`` continues an earlier conversation)."""

    message: str = Field(min_length=1, max_length=MESSAGE_MAX_CHARS)
    conversation_id: uuid.UUID | None = None


class ApiChatRequest(ChatRequest):
    """API-key chat; ``user`` is an optional caller-side label for the conversation."""

    user: str | None = Field(default=None, max_length=EXTERNAL_USER_MAX)


class ChatReply(BaseModel):
    """The assistant's reply to one message."""

    conversation_id: uuid.UUID
    message_id: uuid.UUID
    status: Literal["succeeded", "failed"]
    answer: str | None
    citations: list[Citation]
    grounding: Grounding | None
    demo: bool
    error: ErrorInfo | None = None


class ChatFeedback(RequestModel):
    """Thumbs up/down on an assistant message."""

    rating: Literal[1, -1]
