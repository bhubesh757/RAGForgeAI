"""``core.output``: marks a value as a run output (``run.outputs[node_id]``)."""

from typing import Any, ClassVar

from pydantic import Field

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

OUTPUT_NODE_TYPE = "core.output"
OUTPUT_VALUE_PORT = "value"


class OutputConfig(NodeConfig):
    """Configuration for an output node."""

    name: str = Field(default="output", min_length=1, max_length=100)


class OutputNode(NodeHandler):
    """Terminal node; the runtime records its ``value`` input as the run output."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=OUTPUT_NODE_TYPE,
        display_name="Output",
        category=NodeCategory.IO,
        description="Publishes the connected value as a run output.",
        inputs=[PortSpec(name=OUTPUT_VALUE_PORT, type=PortType.ANY, label="Value")],
    )
    config_model: ClassVar[type[NodeConfig]] = OutputConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Output nodes have no output ports; the runtime reads their input."""
        return NodeResult(outputs={})
