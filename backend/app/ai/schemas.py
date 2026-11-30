"""Request/response schemas of the AI builder and Copilot (contract A, ``types/ai.ts``)."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.api.schemas import NAME_MAX_LENGTH, RequestModel
from app.flows.schema import FlowGraph
from app.flows.schemas import FlowOut
from app.nodes.contract import ValidationIssue
from app.pipelines.schemas import PipelineOut
from app.pipelines.spec import PipelineSpec

PROMPT_MAX_LENGTH = 4000
COPILOT_MAX_MESSAGES = 20
COPILOT_MESSAGE_MAX_LENGTH = 4000
MAX_KNOWLEDGE_BASES = 20

ProposalKind = Literal[
    "create_flow",
    "create_pipeline",
    "create_knowledge_base",
    "create_deployment",
    "create_secret",
    "navigate",
]


class AiStatus(BaseModel):
    """Which model the AI features use for this project."""

    provider: str
    model: str
    local_demo: bool


class GenerateFlowRequest(RequestModel):
    """Generate a flow graph from a natural-language request."""

    prompt: str = Field(min_length=1, max_length=PROMPT_MAX_LENGTH)
    knowledge_base_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_KNOWLEDGE_BASES)
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    create: bool = True


class GenerateFlowResponse(BaseModel):
    """The generated graph, remaining validation issues and the created flow (if any)."""

    name: str
    description: str
    graph: FlowGraph
    explanation: str
    issues: list[ValidationIssue]
    flow: FlowOut | None
    provider: str
    model: str
    local_demo: bool


class GeneratePipelineRequest(RequestModel):
    """Generate a code-pipeline spec from a natural-language request."""

    prompt: str = Field(min_length=1, max_length=PROMPT_MAX_LENGTH)
    knowledge_base_id: uuid.UUID | None = None
    save: bool = False


class GeneratePipelineResponse(BaseModel):
    """The generated spec and the saved pipeline (when ``save``)."""

    name: str
    description: str
    spec: PipelineSpec
    explanation: str
    pipeline: PipelineOut | None
    provider: str
    model: str
    local_demo: bool


class GenerateCodeRequest(RequestModel):
    """Adapt the exported LangGraph script of ``spec`` to a request."""

    prompt: str = Field(min_length=1, max_length=PROMPT_MAX_LENGTH)
    spec: PipelineSpec | None = None


class GenerateCodeResponse(BaseModel):
    """Python source (never executed server-side)."""

    code: str
    explanation: str
    language: Literal["python"] = "python"
    provider: str
    model: str
    local_demo: bool


class CopilotMessage(RequestModel):
    """One chat message."""

    role: Literal["user", "assistant"]
    content: str = Field(max_length=COPILOT_MESSAGE_MAX_LENGTH)


class CopilotRequest(RequestModel):
    """The conversation so far (the last message is normally the user's)."""

    messages: list[CopilotMessage] = Field(min_length=1, max_length=COPILOT_MAX_MESSAGES)


class CopilotProposal(BaseModel):
    """An action the user may apply in the UI; nothing is created server-side."""

    id: str
    kind: ProposalKind
    title: str
    summary: str
    payload: dict[str, Any]


class CopilotResponse(BaseModel):
    """Assistant reply plus proposals."""

    reply: str
    proposals: list[CopilotProposal]
    provider: str
    model: str
    local_demo: bool
