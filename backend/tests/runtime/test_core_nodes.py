"""Core node behavior and config validation."""

import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.nodes.contract import NodeExecutionContext
from app.nodes.core.condition import (
    ConditionConfig,
    ConditionNode,
    ConditionOperator,
    evaluate_condition,
)
from app.nodes.core.input import RUN_INPUTS_VARIABLE, InputConfig, InputNode
from app.nodes.core.output import OutputConfig, OutputNode
from app.nodes.core.text_transform import TextOperation, TextTransformConfig, TextTransformNode


async def _no_log(level: str, message: str) -> None:
    return None


def _ctx(
    settings: Settings, node_id: str = "n", inputs: dict[str, Any] | None = None
) -> NodeExecutionContext:
    return NodeExecutionContext(
        run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        node_id=node_id,
        settings=settings,
        session_factory=None,  # type: ignore[arg-type]  (core nodes never touch the DB)
        emit_log=_no_log,
        variables={RUN_INPUTS_VARIABLE: inputs or {}},
    )


async def test_input_uses_run_input_then_default(settings: Settings) -> None:
    node = InputNode()
    result = await node.execute(_ctx(settings, "q", {"q": "hello"}), InputConfig(), {})
    assert result.outputs == {"text": "hello"}
    result = await node.execute(_ctx(settings, "q"), InputConfig(default_value="dflt"), {})
    assert result.outputs == {"text": "dflt"}
    with pytest.raises(ValidationFailedError):
        await node.execute(_ctx(settings, "q"), InputConfig(name="question"), {})


async def test_output_has_no_output_ports(settings: Settings) -> None:
    result = await OutputNode().execute(_ctx(settings), OutputConfig(), {"value": 1})
    assert result.outputs == {}


@pytest.mark.parametrize(
    ("operation", "template", "expected"),
    [
        (TextOperation.TRIM, None, "Hi There"),
        (TextOperation.LOWERCASE, None, "  hi there "),
        (TextOperation.UPPERCASE, None, "  HI THERE "),
        (TextOperation.TEMPLATE, "Q: {{text}}!", "Q:   Hi There !"),
    ],
)
async def test_text_transform(
    settings: Settings, operation: TextOperation, template: str | None, expected: str
) -> None:
    config = TextTransformConfig(operation=operation, template=template)
    result = await TextTransformNode().execute(_ctx(settings), config, {"text": "  Hi There "})
    assert result.outputs == {"text": expected}


def test_template_operation_requires_template() -> None:
    with pytest.raises(ValidationError):
        TextTransformConfig(operation=TextOperation.TEMPLATE)


@pytest.mark.parametrize(
    ("operator", "value", "case_sensitive", "text", "expected"),
    [
        (ConditionOperator.CONTAINS, "YES", False, "oh yes", True),
        (ConditionOperator.CONTAINS, "YES", True, "oh yes", False),
        (ConditionOperator.EQUALS, "abc", False, "ABC", True),
        (ConditionOperator.EQUALS, "abc", False, "abcd", False),
        (ConditionOperator.NOT_EMPTY, None, False, "   ", False),
        (ConditionOperator.NOT_EMPTY, None, False, "x", True),
        (ConditionOperator.REGEX, r"^\d+$", False, "123", True),
        (ConditionOperator.REGEX, r"^\d+$", False, "12a", False),
    ],
)
def test_condition_evaluation(
    operator: ConditionOperator, value: str | None, case_sensitive: bool, text: str, expected: bool
) -> None:
    config = ConditionConfig(operator=operator, value=value, case_sensitive=case_sensitive)
    assert evaluate_condition(config, text) is expected


async def test_condition_activates_one_port(settings: Settings) -> None:
    config = ConditionConfig(operator=ConditionOperator.CONTAINS, value="yes")
    node = ConditionNode()
    assert (await node.execute(_ctx(settings), config, {"text": "yes"})).outputs == {"true": "yes"}
    assert (await node.execute(_ctx(settings), config, {"text": "no"})).outputs == {"false": "no"}


@pytest.mark.parametrize(
    "config",
    [{"operator": "contains"}, {"operator": "regex", "value": "("}, {"operator": "nope"}, {"x": 1}],
)
def test_condition_config_errors(config: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ConditionConfig.model_validate(config)
