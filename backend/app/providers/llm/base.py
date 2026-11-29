"""LLM provider interface: request/response models and the provider base class."""

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.core.errors import ProviderError
from app.nodes.values import CitationSource, PromptMessage


class LLMProviderInfo(BaseModel):
    """Public description of an LLM provider (never contains credentials)."""

    id: str
    display_name: str
    models: list[str]
    default_model: str
    configured: bool
    local_demo: bool
    supports_temperature: bool
    supports_tools: bool = False


class LLMRequest(BaseModel):
    """A generation request. ``system`` is kept separate from (untrusted) message content.

    ``temperature`` is only set for providers whose ``supports_temperature`` is True.
    """

    model: str
    system: str
    messages: list[PromptMessage]
    sources: list[CitationSource] = []
    max_tokens: int
    temperature: float | None = None


class LLMUsage(BaseModel):
    """Token usage reported by the provider."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class LLMResponse(BaseModel):
    """Generated text plus metadata. ``usage`` is ``None`` when the provider has none."""

    text: str
    model: str
    finish_reason: str | None = None
    usage: LLMUsage | None = None


class AgentRole(StrEnum):
    """Roles in a provider-neutral tool-calling conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolSpec(BaseModel):
    """A tool the model may call (``parameters`` is a JSON Schema of type ``object``)."""

    name: str
    description: str
    parameters: dict[str, Any]


class ToolCall(BaseModel):
    """A tool invocation requested by the model.

    ``provider_data`` carries opaque provider fields that must be echoed back on the next
    turn (e.g. Gemini ``thoughtSignature``); it never holds credentials.
    """

    id: str
    name: str
    arguments: dict[str, Any] = {}
    provider_data: dict[str, Any] = {}


class ToolResult(BaseModel):
    """The outcome of one tool call, fed back to the model."""

    call_id: str
    name: str
    content: str
    is_error: bool = False


class AgentMessage(BaseModel):
    """One turn: user text, assistant text and/or tool calls, or tool results."""

    role: AgentRole
    content: str = ""
    tool_calls: list[ToolCall] = []
    tool_results: list[ToolResult] = []


class ToolCallingRequest(BaseModel):
    """A tool-calling generation request.

    ``sources`` are the numbered citation sources gathered so far (used by the local
    extractive demo provider; real models see them through tool results).
    """

    model: str
    system: str
    messages: list[AgentMessage]
    tools: list[ToolSpec] = []
    sources: list[CitationSource] = []
    max_tokens: int
    temperature: float | None = None


class ToolCallingResponse(BaseModel):
    """Assistant text and/or requested tool calls (empty ``tool_calls`` = final answer)."""

    text: str = ""
    tool_calls: list[ToolCall] = []
    model: str
    finish_reason: str | None = None
    usage: LLMUsage | None = None


class LLMProvider(ABC):
    """Generates an answer from a prompt.

    Implementations raise :class:`app.core.errors.ProviderError` /
    :class:`app.core.errors.ProviderRateLimitedError` with client-safe messages.
    """

    provider_id: str
    display_name: str
    local_demo: bool
    supports_temperature: bool
    supports_tools: bool = False

    @property
    @abstractmethod
    def models(self) -> list[str]:
        """Models offered by this provider."""

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Model used when the caller does not choose one."""

    @property
    @abstractmethod
    def configured(self) -> bool:
        """Whether credentials/configuration are present."""

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a response for ``request``."""

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        """One model turn that may request tool calls; providers opt in via ``supports_tools``."""
        raise ProviderError(f"LLM provider '{self.provider_id}' does not support tool calling")

    def info(self) -> LLMProviderInfo:
        """Describe this provider for API listings."""
        return LLMProviderInfo(
            id=self.provider_id,
            display_name=self.display_name,
            models=self.models,
            default_model=self.default_model,
            configured=self.configured,
            local_demo=self.local_demo,
            supports_temperature=self.supports_temperature,
            supports_tools=self.supports_tools,
        )
