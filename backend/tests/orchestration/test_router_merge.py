"""``orchestration.router`` branching and ``orchestration.merge``."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.nodes.orchestration import router as router_module
from app.nodes.orchestration.merge import MergeConfig, MergeNode
from app.nodes.orchestration.router import (
    RouteOption,
    RouterConfig,
    RouterNode,
    keyword_route,
    parse_route_reply,
)
from tests.nodes_rag.support import LogSink, make_context
from tests.orchestration.support import ScriptedProvider

ROUTES = [
    RouteOption(label="billing", description="invoices, payments, refunds"),
    RouteOption(label="technical", description="errors, bugs, crashes"),
    RouteOption(label="account", description="login, password"),
]


@pytest.mark.parametrize(
    ("text", "port"),
    [
        ("I need a refund for my last invoice", "route_a"),
        ("The app crashes with errors on startup", "route_b"),
        ("I forgot my password", "route_c"),
        ("What a lovely day", "fallback"),
    ],
)
async def test_local_demo_router_uses_keyword_overlap(
    settings: Settings, text: str, port: str
) -> None:
    logs = LogSink()
    result = await RouterNode().execute(
        make_context(settings, logs=logs), RouterConfig(routes=ROUTES), {"text": text}
    )
    assert result.outputs == {port: text}  # only the chosen port is active
    assert "keyword overlap" in logs.lines[-1][1]


def test_keyword_route_ties_choose_first() -> None:
    assert keyword_route(ROUTES, "refunds and bugs") == 0
    assert keyword_route(ROUTES, "") is None


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("billing", 0),
        ("  Technical. ", 1),
        ('"account"', 2),
        ("The best route is account.", 2),
        ("NONE", None),
        ("billing or technical", None),
        ("", None),
    ],
)
def test_parse_route_reply(reply: str, expected: int | None) -> None:
    assert parse_route_reply(ROUTES, reply) == expected


async def test_llm_router_asks_model_and_branches(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = ScriptedProvider([], route_reply="technical")

    async def fake_resolve(*_args: Any) -> ScriptedProvider:
        return provider

    monkeypatch.setattr(router_module, "resolve_llm_provider", fake_resolve)
    result = await RouterNode().execute(
        make_context(settings), RouterConfig(routes=ROUTES, provider="scripted"), {"text": "hi"}
    )
    assert result.outputs == {"route_b": "hi"}
    [request] = provider.generate_requests
    assert "- billing: invoices, payments, refunds" in request.messages[0].content
    assert "<text>\nhi\n</text>" in request.messages[0].content
    assert request.temperature == 0.0
    assert result.metrics.provider == "scripted"


def test_router_config_validation() -> None:
    with pytest.raises(ValidationError):
        RouterConfig(routes=[RouteOption(label="a"), RouteOption(label="A")])
    with pytest.raises(ValidationError):
        RouterConfig(routes=[RouteOption(label=str(i)) for i in range(4)])
    with pytest.raises(ValidationError):
        RouterConfig(routes=[RouteOption(label="none")])
    assert len(RouterConfig().routes) == 2


async def test_merge_joins_present_inputs(settings: Settings) -> None:
    ctx = make_context(settings)
    result = await MergeNode().execute(
        ctx, MergeConfig(), {"b": "second", "a": {"text": "first", "citations": []}}
    )
    assert result.outputs == {"text": "first\n\nsecond"}
    templated = await MergeNode().execute(
        ctx, MergeConfig(template="A={a}; C={c}"), {"a": "x", "d": {"k": 1}}
    )
    assert templated.outputs == {"text": "A=x; C="}
    other = await MergeNode().execute(ctx, MergeConfig(separator=" | "), {"c": 3, "d": [1]})
    assert other.outputs == {"text": "3 | [1]"}


async def test_merge_without_inputs_is_inactive(settings: Settings) -> None:
    result = await MergeNode().execute(make_context(settings), MergeConfig(), {})
    assert result.outputs == {}


def test_merge_template_validation() -> None:
    with pytest.raises(ValidationError):
        MergeConfig(template="{e}")
    with pytest.raises(ValidationError):
        MergeConfig(template="{a!r}")
    with pytest.raises(ValidationError):
        MergeConfig(template="{a")
    assert MergeConfig(template="{{literal}} {a}").template
