"""``core.condition``: routes text to the ``true`` or ``false`` port."""

import asyncio
import re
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

TRUE_PORT = "true"
FALSE_PORT = "false"


class ConditionOperator(StrEnum):
    """Supported comparisons."""

    CONTAINS = "contains"
    EQUALS = "equals"
    NOT_EMPTY = "not_empty"
    REGEX = "regex"


class ConditionConfig(NodeConfig):
    """Configuration for the condition node."""

    operator: ConditionOperator = ConditionOperator.NOT_EMPTY
    value: str | None = None
    case_sensitive: bool = False

    @model_validator(mode="after")
    def _check_value(self) -> Self:
        if self.operator is not ConditionOperator.NOT_EMPTY and self.value is None:
            raise ValueError(f"value is required for operator '{self.operator}'")
        if self.operator is ConditionOperator.REGEX:
            try:
                re.compile(self.value or "")
            except re.error as exc:
                raise ValueError(f"invalid regular expression: {exc}") from exc
        return self


def evaluate_condition(config: ConditionConfig, text: str) -> bool:
    """Return whether ``text`` satisfies the configured condition."""
    if config.operator is ConditionOperator.NOT_EMPTY:
        return bool(text.strip())
    value = config.value or ""
    if config.operator is ConditionOperator.REGEX:
        flags = 0 if config.case_sensitive else re.IGNORECASE
        return re.search(value, text, flags) is not None
    left, right = (text, value) if config.case_sensitive else (text.casefold(), value.casefold())
    if config.operator is ConditionOperator.CONTAINS:
        return right in left
    return left == right


class ConditionNode(NodeHandler):
    """Activates exactly one output port; nodes fed only by the other port are skipped."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="core.condition",
        display_name="Condition",
        category=NodeCategory.LOGIC,
        description="Branch on contains / equals / not empty / regex.",
        inputs=[PortSpec(name="text", type=PortType.TEXT, label="Text")],
        outputs=[
            PortSpec(name=TRUE_PORT, type=PortType.TEXT, label="True"),
            PortSpec(name=FALSE_PORT, type=PortType.TEXT, label="False"),
        ],
    )
    config_model: ClassVar[type[NodeConfig]] = ConditionConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Evaluate the condition (off the event loop, so a slow regex cannot block it)."""
        assert isinstance(config, ConditionConfig)  # noqa: S101
        text = str(inputs["text"])
        matched = await asyncio.to_thread(evaluate_condition, config, text)
        return NodeResult(outputs={TRUE_PORT if matched else FALSE_PORT: text})
