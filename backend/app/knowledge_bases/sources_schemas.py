"""Website source schemas (Contract S)."""

import uuid
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from app.api.schemas import ApiModel, RequestModel
from app.db.models.knowledge import KbSourceKind, KbSourceStatus

MIN_PAGES = 1
MAX_PAGES = 20
DEFAULT_PAGES = 10
MAX_URL_CHARS = 2048


class KbSourceCreate(RequestModel):
    """Add a website to a knowledge base (``page``, ``sitemap`` or same-path ``crawl``)."""

    kind: KbSourceKind
    url: str = Field(min_length=1, max_length=MAX_URL_CHARS)
    max_pages: int = Field(default=DEFAULT_PAGES, ge=MIN_PAGES, le=MAX_PAGES)

    @field_validator("url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        """Require an absolute http(s) URL without credentials or fragments."""
        url = value.strip()
        try:
            parts = urlsplit(url)
        except ValueError:
            raise ValueError("url must be a valid http(s) URL") from None
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("url must be an absolute http:// or https:// URL")
        if parts.username or parts.password:
            raise ValueError("url must not contain credentials")
        if any(char.isspace() for char in url):
            raise ValueError("url must not contain whitespace")
        return parts._replace(fragment="").geturl()


class KbSourceOut(ApiModel):
    """A website source and its last sync outcome."""

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    kind: KbSourceKind
    url: str
    max_pages: int
    status: KbSourceStatus
    page_count: int
    last_synced_at: datetime | None
    last_error: dict[str, Any] | None
    last_report: dict[str, Any] | None
    created_at: datetime


class KbSourceList(BaseModel):
    """List wrapper."""

    items: list[KbSourceOut]
