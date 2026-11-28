"""Versioned flow graph schema shared by the visual builder and the runtime.

Execution semantics (nodes, edges, config) are kept separate from UI layout
(``position`` / ``ui``), which the runtime ignores.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

FLOW_SCHEMA_VERSION: Literal[1] = 1


class Position(BaseModel):
    """Canvas position (UI layout only)."""

    x: float = 0.0
    y: float = 0.0


class FlowNode(BaseModel):
    """A node instance in a flow graph."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_\-]+$")
    type: str = Field(min_length=1, max_length=100)
    config: dict[str, Any] = {}
    label: str | None = Field(default=None, max_length=200)
    position: Position = Position()
    ui: dict[str, Any] = {}


class FlowEdge(BaseModel):
    """A directed connection from a source output port to a target input port."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=200)
    source: str
    source_port: str
    target: str
    target_port: str


class FlowGraph(BaseModel):
    """The complete flow definition stored on ``flows.graph`` and ``flow_versions.graph``."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = FLOW_SCHEMA_VERSION
    nodes: list[FlowNode] = []
    edges: list[FlowEdge] = []
    viewport: dict[str, float] = {}
