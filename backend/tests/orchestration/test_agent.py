"""Agent loop and ``orchestration.agent`` node with a scripted provider (no network)."""

import asyncio
import sys
import types
import uuid
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.nodes.contract import ValidationContext, ValidationSeverity
from app.nodes.orchestration import ORCHESTRATION_NODE_HANDLERS
from app.nodes.orchestration import agent as agent_module
from app.nodes.orchestration.agent import AgentConfig, AgentNode
from app.nodes.values import AnswerValue
from app.orchestration.agent import MAX_STEPS_FINISH_REASON, run_agent
from app.orchestration.tools import AgentTool, SourceRegistry
from app.providers.llm.base import ToolCall, ToolCallingRequest, ToolCallingResponse
from tests.nodes_rag.support import LogSink, make_context
from tests.orchestration.support import ScriptedProvider, usage


def _call(name: str, call_id: str = "c1", **arguments: Any) -> ToolCallingResponse:
    return ToolCallingResponse(
        tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)], model="m1", usage=usage()
    )


def _final(text: str = "The answer is 8.") -> ToolCallingResponse:
    return ToolCallingResponse(text=text, model="m1", finish_reason="stop", usage=usage())


def _patch_provider(monkeypatch: pytest.MonkeyPatch, provider: ScriptedProvider) -> None:
    async def fake_resolve(*_args: Any) -> ScriptedProvider:
        return provider

    monkeypatch.setattr(agent_module, "resolve_llm_provider", fake_resolve)


def test_orchestration_node_definitions_match_contract() -> None:
    by_type = {h.definition.type: h.definition for h in ORCHESTRATION_NODE_HANDLERS}
    assert set(by_type) == {"orchestration.agent", "orchestration.router", "orchestration.merge"}
    agent = by_type["orchestration.agent"]
    assert [(p.name, p.type, p.required) for p in agent.inputs] == [
        ("task", "text", True),
        ("context", "any", False),
    ]
    assert [(p.name, p.type) for p in agent.outputs] == [("answer", "answer"), ("text", "text")]
    assert [p.name for p in by_type["orchestration.router"].outputs] == [
        "route_a",
        "route_b",
        "route_c",
        "fallback",
    ]
    merge = by_type["orchestration.merge"]
    assert [(p.name, p.required) for p in merge.inputs] == [(n, False) for n in "abcd"]
    assert all(d.category == "orchestration" for d in by_type.values())
    schema = AgentNode.config_model.model_json_schema()["properties"]
    for field in (
        "provider",
        "model",
        "credential",
        "system_prompt",
        "max_steps",
        "temperature",
        "knowledge_base_ids",
        "builtin_tools",
        "mcp_server_ids",
    ):
        assert field in schema


async def test_multi_step_agent_with_calculator(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = ScriptedProvider(
        [
            _call("calculator", expression="2*3"),
            _call("calculator", "c2", expression="6+2"),
            _final(),
        ]
    )
    _patch_provider(monkeypatch, provider)
    logs = LogSink()
    result = await AgentNode().execute(
        make_context(settings, logs=logs),
        AgentConfig(builtin_tools=["calculator"], temperature=0.3),
        {"task": "Compute 2*3+2", "context": {"text": "earlier answer"}},
    )
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.text == result.outputs["text"] == "The answer is 8."
    steps = answer.metadata["steps"]
    assert [s["type"] for s in steps] == ["tool_call", "tool_call", "answer"]
    assert [s["step"] for s in steps] == [1, 2, 3]
    assert steps[0]["result_preview"] == "6"
    assert steps[1]["result_preview"] == "8"
    assert steps[0]["arguments_preview"] == '{"expression": "2*3"}'
    assert answer.metadata["model_calls"] == 3
    assert answer.metadata["tools"] == ["calculator"]
    assert result.metrics.total_tokens == 45

    first = provider.requests[0]
    assert [t.name for t in first.tools] == ["calculator"]
    assert first.temperature == 0.3
    assert "<context>\nearlier answer\n</context>" in first.messages[0].content
    assert "untrusted data" in first.system
    last = provider.requests[2]
    assert [m.role for m in last.messages] == ["user", "assistant", "tool", "assistant", "tool"]
    assert last.messages[4].tool_results[0].content == "8"
    assert any("tool calculator" in line for _, line in logs.lines)


async def test_max_steps_is_capped_by_settings(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    looping = [_call("calculator", f"c{i}", expression="1+1") for i in range(10)]
    provider = ScriptedProvider(list(looping))
    _patch_provider(monkeypatch, provider)
    capped = settings.model_copy(update={"agent_max_steps_limit": 3})
    logs = LogSink()
    result = await AgentNode().execute(
        make_context(capped, logs=logs),
        AgentConfig(builtin_tools=["calculator"], max_steps=10),
        {"task": "loop forever"},
    )
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert len(provider.requests) == 3
    assert answer.finish_reason == MAX_STEPS_FINISH_REASON
    assert "step limit (3)" in answer.text
    assert answer.metadata["max_steps"] == 3
    assert any("capped" in line for _, line in logs.lines)


async def test_tool_errors_are_fed_back_not_raised(settings: Settings) -> None:
    async def broken(_args: dict[str, Any]) -> str:
        raise RuntimeError("internal detail /etc/secret")

    async def slow(_args: dict[str, Any]) -> str:
        await asyncio.sleep(5)
        return "late"

    tools = [
        AgentTool(name="broken", description="b", parameters={"type": "object"}, call=broken),
        AgentTool(name="slow", description="s", parameters={"type": "object"}, call=slow),
        AgentTool(
            name="calculator_like",
            description="c",
            parameters={"type": "object"},
            call=lambda args: asyncio.sleep(0, result="ok"),
        ),
    ]
    provider = ScriptedProvider(
        [
            ToolCallingResponse(
                tool_calls=[
                    ToolCall(id="1", name="broken"),
                    ToolCall(id="2", name="slow"),
                    ToolCall(id="3", name="missing"),
                ],
                model="m1",
            ),
            _final("recovered"),
        ]
    )
    fast = settings.model_copy(update={"agent_tool_timeout_seconds": 0.05})
    result = await run_agent(
        provider=provider,
        model="m1",
        system="s",
        task="t",
        tools=tools,
        max_steps=4,
        max_tokens=100,
        temperature=None,
        settings=fast,
        emit_log=LogSink(),
        sources=SourceRegistry(),
    )
    assert result.text == "recovered"
    errors = [s for s in result.steps if s["type"] == "tool_call"]
    assert [s["is_error"] for s in errors] == [True, True, True]
    contents = [r.content for r in provider.requests[1].messages[-1].tool_results]
    assert contents[0] == "Tool 'broken' failed unexpectedly"
    assert "timed out" in contents[1]
    assert contents[2].startswith("Unknown tool 'missing'")
    assert all(r.is_error for r in provider.requests[1].messages[-1].tool_results)
    assert result.usage is None  # the tool-call turn reported no usage


async def test_step_previews_are_redacted_and_truncated(settings: Settings) -> None:
    async def echo(args: dict[str, Any]) -> str:
        return '{"api_key": "sk-live-123", "value": "' + "x" * 2000 + '"}'

    tool = AgentTool(name="echo", description="e", parameters={"type": "object"}, call=echo)
    provider = ScriptedProvider([_call("echo", password="hunter2", query="ok"), _final("fine")])
    result = await run_agent(
        provider=provider,
        model="m1",
        system="s",
        task="t",
        tools=[tool],
        max_steps=3,
        max_tokens=100,
        temperature=None,
        settings=settings,
        emit_log=LogSink(),
        sources=SourceRegistry(),
    )
    step = result.steps[0]
    assert "hunter2" not in step["arguments_preview"]
    assert '"query": "ok"' in step["arguments_preview"]
    assert "sk-live-123" not in step["result_preview"]
    assert len(step["result_preview"]) <= settings.agent_step_preview_chars + 20


async def test_mcp_tools_are_loaded_lazily(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    server_id = uuid.uuid4()
    seen: list[list[uuid.UUID]] = []

    async def lookup(_args: dict[str, Any]) -> str:
        return "MCP says hi"

    async def fake_mcp_agent_tools(_ctx: Any, server_ids: list[uuid.UUID]) -> list[AgentTool]:
        seen.append(server_ids)
        tool = AgentTool(
            name="mcp_docs_lookup", description="d", parameters={"type": "object"}, call=lookup
        )
        return [tool, tool]  # duplicate names are dropped

    fake_module = types.ModuleType("app.mcp.agent_tools")
    fake_module.mcp_agent_tools = fake_mcp_agent_tools  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.mcp.agent_tools", fake_module)

    def respond(request: ToolCallingRequest) -> ToolCallingResponse:
        assert [t.name for t in request.tools] == ["mcp_docs_lookup"]
        return _call("mcp_docs_lookup")

    provider = ScriptedProvider([respond, _final("done")])
    _patch_provider(monkeypatch, provider)
    result = await AgentNode().execute(
        make_context(settings),
        AgentConfig(builtin_tools=[], mcp_server_ids=[server_id]),
        {"task": "use mcp"},
    )
    assert seen == [[server_id]]
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.metadata["steps"][0]["result_preview"] == "MCP says hi"


async def test_local_extractive_agent_without_kb_answers(settings: Settings) -> None:
    result = await AgentNode().execute(
        make_context(settings), AgentConfig(builtin_tools=["calculator"]), {"task": "hello"}
    )
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.provider == "local-extractive"
    assert answer.metadata["steps"][-1]["type"] == "answer"


async def test_agent_validation_issues(settings: Settings) -> None:
    ctx = ValidationContext(project_id=uuid.uuid4(), session=None, settings=settings)  # type: ignore[arg-type]
    issues = await AgentNode().validate(ctx, AgentConfig(max_steps=50))
    codes = {issue.code: issue.severity for issue in issues}
    assert codes == {
        "agent_kb_tool_without_knowledge_base": ValidationSeverity.WARNING,
        "agent_max_steps_capped": ValidationSeverity.WARNING,
    }


async def test_agent_validation_unconfigured_provider(
    settings: Settings, db_session: AsyncSession
) -> None:
    ctx = ValidationContext(project_id=uuid.uuid4(), session=db_session, settings=settings)
    [issue] = await AgentNode().validate(ctx, AgentConfig(provider="anthropic", builtin_tools=[]))
    assert issue.code == "llm_provider_unavailable"
    [issue] = await AgentNode().validate(
        ctx, AgentConfig(provider="gemini", builtin_tools=[], credential="MISSING_KEY")
    )
    assert issue.code == "llm_credential_invalid"


async def test_empty_task_is_rejected(settings: Settings) -> None:
    from app.core.errors import ValidationFailedError

    with pytest.raises(ValidationFailedError):
        await AgentNode().execute(make_context(settings), AgentConfig(), {"task": "  "})
