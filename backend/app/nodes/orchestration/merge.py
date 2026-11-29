"""``orchestration.merge``: joins up to four optional inputs into one text."""

import string
from typing import Any, ClassVar, Self

from pydantic import Field, model_validator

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
from app.nodes.orchestration.values import value_to_text

MERGE_NODE_TYPE = "orchestration.merge"
MERGE_INPUTS = ("a", "b", "c", "d")
TEXT_OUTPUT = "text"
SEPARATOR_MAX_CHARS = 200
TEMPLATE_MAX_CHARS = 20_000
DEFAULT_SEPARATOR = "\n\n"


class MergeConfig(NodeConfig):
    """Join with ``separator``, or render ``template`` using ``{a}``..``{d}``."""

    separator: str = Field(default=DEFAULT_SEPARATOR, max_length=SEPARATOR_MAX_CHARS)
    template: str | None = Field(
        default=None,
        max_length=TEMPLATE_MAX_CHARS,
        description="Optional template with {a} {b} {c} {d}; skipped inputs render empty",
    )

    @model_validator(mode="after")
    def _check_template(self) -> Self:
        if self.template is None:
            return self
        try:
            fields = [
                (name, spec, conversion)
                for _, name, spec, conversion in string.Formatter().parse(self.template)
                if name is not None
            ]
        except ValueError as exc:
            raise ValueError(f"template has unbalanced braces: {exc}") from None
        unknown = sorted({name for name, _, _ in fields if name not in MERGE_INPUTS})
        if unknown:
            raise ValueError(
                f"unknown template variable(s): {', '.join(unknown)}; allowed: {{a}} {{b}} "
                "{c} {d} (escape literal braces as {{ }})"
            )
        if any(spec or conversion for _, spec, conversion in fields):
            raise ValueError("template variables must not use format specs or conversions")
        return self


class MergeNode(NodeHandler):
    """Inputs fed by skipped/inactive branches are ignored; no inputs -> inactive output."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=MERGE_NODE_TYPE,
        display_name="Merge",
        category=NodeCategory.ORCHESTRATION,
        description=(
            "Combines up to four branch results into one text (e.g. after a router). "
            "Inputs from skipped branches are ignored."
        ),
        inputs=[
            PortSpec(name=name, type=PortType.ANY, label=name.upper(), required=False)
            for name in MERGE_INPUTS
        ],
        outputs=[PortSpec(name=TEXT_OUTPUT, type=PortType.TEXT, label="Text")],
    )
    config_model: ClassVar[type[NodeConfig]] = MergeConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Merge the present inputs in a..d order."""
        assert isinstance(config, MergeConfig)  # noqa: S101
        present = {name: value_to_text(inputs[name]) for name in MERGE_INPUTS if name in inputs}
        if not present:
            return NodeResult(outputs={})
        if config.template is not None:
            values = {name: present.get(name, "") for name in MERGE_INPUTS}
            return NodeResult(outputs={TEXT_OUTPUT: config.template.format_map(values)})
        return NodeResult(outputs={TEXT_OUTPUT: config.separator.join(present.values())})
