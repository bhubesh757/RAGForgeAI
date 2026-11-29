"""Flow template API schemas."""

import uuid

from pydantic import BaseModel, Field

from app.api.schemas import NAME_MAX_LENGTH, RequestModel

TEMPLATE_ID_MAX_LENGTH = 100


class FlowTemplateOut(BaseModel):
    """A template in the gallery."""

    id: str
    name: str
    description: str
    tags: list[str]
    node_count: int


class FlowFromTemplate(RequestModel):
    """Create a flow from a template, optionally bound to a knowledge base."""

    template_id: str = Field(min_length=1, max_length=TEMPLATE_ID_MAX_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    knowledge_base_id: uuid.UUID | None = None
