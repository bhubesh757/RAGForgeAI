"""``core.input``: exposes one run input value as text."""

from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import ValidationFailedError
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeResult,
    PortSpec,
    PortType,
)

INPUT_NODE_TYPE = "core.input"
RUN_INPUTS_VARIABLE = "run_inputs"
"""Execution-context variable holding ``run.inputs`` (input node id -> value)."""


class InputConfig(NodeConfig):
    """Configuration for an input node."""

    name: str = Field(default="input", min_length=1, max_length=100)
    default_value: str | None = None


class InputNode(NodeHandler):
    """Emits ``run.inputs[node_id]`` (or the configured default) on its ``text`` port."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=INPUT_NODE_TYPE,
        display_name="Input",
        category=NodeCategory.IO,
        description="A text value supplied when the flow is run.",
        outputs=[PortSpec(name="text", type=PortType.TEXT, label="Text")],
    )
    config_model: ClassVar[type[NodeConfig]] = InputConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Return the run input for this node."""
        assert isinstance(config, InputConfig)  # noqa: S101
        run_inputs: dict[str, Any] = ctx.variables.get(RUN_INPUTS_VARIABLE, {})
        value = run_inputs.get(ctx.node_id, config.default_value)
        if value is None:
            raise ValidationFailedError(f"No value was provided for input '{config.name}'")
        return NodeResult(outputs={"text": str(value)})
