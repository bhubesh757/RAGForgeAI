"""``core.text_transform``: simple deterministic text operations."""

from enum import StrEnum
from typing import Any, ClassVar, Self

from pydantic import model_validator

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

TEXT_PLACEHOLDER = "{{text}}"


class TextOperation(StrEnum):
    """Supported transformations."""

    TRIM = "trim"
    LOWERCASE = "lowercase"
    UPPERCASE = "uppercase"
    TEMPLATE = "template"


class TextTransformConfig(NodeConfig):
    """Configuration for the text transform node."""

    operation: TextOperation = TextOperation.TRIM
    template: str | None = None

    @model_validator(mode="after")
    def _template_required(self) -> Self:
        if self.operation is TextOperation.TEMPLATE and not self.template:
            raise ValueError("template is required when operation is 'template'")
        return self


def apply_transform(config: TextTransformConfig, text: str) -> str:
    """Apply the configured operation to ``text``."""
    match config.operation:
        case TextOperation.TRIM:
            return text.strip()
        case TextOperation.LOWERCASE:
            return text.lower()
        case TextOperation.UPPERCASE:
            return text.upper()
        case TextOperation.TEMPLATE:
            return (config.template or "").replace(TEXT_PLACEHOLDER, text)


class TextTransformNode(NodeHandler):
    """Transforms its text input."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="core.text_transform",
        display_name="Text Transform",
        category=NodeCategory.TRANSFORM,
        description="Trim, change case, or render a template using {{text}}.",
        inputs=[PortSpec(name="text", type=PortType.TEXT, label="Text")],
        outputs=[PortSpec(name="text", type=PortType.TEXT, label="Text")],
    )
    config_model: ClassVar[type[NodeConfig]] = TextTransformConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Return the transformed text."""
        assert isinstance(config, TextTransformConfig)  # noqa: S101
        return NodeResult(outputs={"text": apply_transform(config, str(inputs["text"]))})
