"""Node contract: definition metadata, execution context and handler interface.

Every node type implements :class:`NodeHandler` and is registered in
``app.nodes.registry``. The frontend obtains definitions from
``GET /api/v1/node-types`` so frontend and backend node types never drift.
"""

import uuid
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings


class PortType(StrEnum):
    """Data types flowing along edges. A target port of type ANY accepts every type."""

    TEXT = "text"
    KNOWLEDGE_BASE = "knowledge_base"
    RETRIEVAL = "retrieval"
    PROMPT = "prompt"
    ANSWER = "answer"
    ANY = "any"


class NodeCategory(StrEnum):
    """Palette categories."""

    IO = "input_output"
    KNOWLEDGE = "knowledge"
    RETRIEVAL = "retrieval"
    PROMPTS = "prompts"
    MODELS = "models"
    LOGIC = "logic"
    TRANSFORM = "transform"
    ORCHESTRATION = "orchestration"
    TOOLS = "tools"


class PortSpec(BaseModel):
    """An input or output port on a node."""

    name: str
    type: PortType
    label: str
    required: bool = True
    description: str = ""


class NodeDefinition(BaseModel):
    """Static metadata describing a node type (served to the frontend)."""

    type: str = Field(pattern=r"^[a-z]+\.[a-z_]+$")
    version: int = 1
    display_name: str
    category: NodeCategory
    description: str
    inputs: list[PortSpec] = []
    outputs: list[PortSpec] = []
    config_schema: dict[str, Any] = {}
    timeout_seconds: float | None = None
    max_retries: int = 0
    secret_config_fields: list[str] = []
    ui: dict[str, Any] = {}


class NodeConfig(BaseModel):
    """Base class for node configuration models. Unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")


class ValidationSeverity(StrEnum):
    """Severity of a flow validation issue. Errors block execution."""

    ERROR = "error"
    WARNING = "warning"


class ValidationIssue(BaseModel):
    """An actionable validation finding, optionally pinned to a node/edge/field."""

    code: str
    message: str
    severity: ValidationSeverity = ValidationSeverity.ERROR
    node_id: str | None = None
    edge_id: str | None = None
    field: str | None = None


@dataclass(frozen=True)
class ValidationContext:
    """Context for node-specific semantic validation (e.g. referenced KB exists)."""

    project_id: uuid.UUID
    session: AsyncSession
    settings: Settings


LogEmitter = Callable[[str, str], Awaitable[None]]
"""``await emit_log(level, message)`` appends a log line to the node trace and event stream."""


@dataclass(frozen=True)
class NodeExecutionContext:
    """Per-node execution context provided by the runtime.

    ``session_factory`` is used for short-lived DB sessions; nodes must not hold a
    session across awaits on external providers.
    """

    run_id: uuid.UUID
    project_id: uuid.UUID
    node_id: str
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    emit_log: LogEmitter
    variables: dict[str, Any] = field(default_factory=dict)


class NodeMetrics(BaseModel):
    """Metrics a node may report. Unknown values stay ``None`` (never fabricated)."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cost_usd: float | None = None
    provider: str | None = None
    model: str | None = None


class NodeResult(BaseModel):
    """Output of a node execution.

    ``outputs`` maps output port name -> JSON-serializable value. An output port
    omitted from ``outputs`` is *inactive*: downstream nodes fed only through
    inactive ports are skipped (used by the Condition node for branching).
    """

    outputs: dict[str, Any]
    metrics: NodeMetrics = NodeMetrics()


class NodeHandler(ABC):
    """Base class for all node implementations."""

    definition: ClassVar[NodeDefinition]
    config_model: ClassVar[type[NodeConfig]]

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """Semantic validation beyond the config schema. Default: no extra checks."""
        return []

    @abstractmethod
    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Execute the node with validated config and resolved inputs (port name -> value)."""
