"""Bounded tool-using agent loop (provider-neutral).

Each model call is one *step*; the loop stops at the first response without tool calls or
after ``max_steps`` model calls. Tool calls run with a per-tool timeout; failures (unknown
tool, bad arguments, timeouts, tool errors) are fed back to the model as error results
instead of failing the run. Every step is logged via ``emit_log`` and recorded (with
redacted, truncated previews) in the returned ``steps``.
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.nodes.contract import LogEmitter
from app.observability.logging import get_logger
from app.observability.redaction import redact
from app.orchestration.tools import AgentTool, SourceRegistry, ToolError
from app.providers.llm.base import (
    AgentMessage,
    AgentRole,
    LLMProvider,
    LLMUsage,
    ToolCall,
    ToolCallingRequest,
    ToolResult,
    ToolSpec,
)

_logger = get_logger(__name__)

LOG_INFO = "info"
LOG_WARNING = "warning"
STEP_TOOL_CALL = "tool_call"
STEP_ANSWER = "answer"
MAX_STEPS_FINISH_REASON = "max_steps"
TRUNCATION_MARKER = " …[truncated]"
_MS_PER_SECOND = 1000
MAX_STEPS_ANSWER = (
    "The agent stopped after reaching its step limit ({max_steps}) without a final answer."
)


@dataclass
class AgentRunResult:
    """Final text plus the recorded steps and aggregated usage."""

    text: str
    model: str
    finish_reason: str | None
    steps: list[dict[str, Any]] = field(default_factory=list)
    usage: LLMUsage | None = None
    model_calls: int = 0


def truncate(text: str, limit: int) -> str:
    """Cut ``text`` to ``limit`` characters, marking the cut."""
    return text if len(text) <= limit else text[:limit] + TRUNCATION_MARKER


def preview_arguments(arguments: dict[str, Any], limit: int) -> str:
    """Redacted, truncated JSON preview of tool arguments."""
    return truncate(json.dumps(redact(arguments), default=str, ensure_ascii=False), limit)


def preview_result(content: str, limit: int) -> str:
    """Redacted (when JSON), truncated preview of a tool result."""
    try:
        parsed = json.loads(content)
    except ValueError:
        return truncate(content, limit)
    return truncate(json.dumps(redact(parsed), default=str, ensure_ascii=False), limit)


class _UsageTotal:
    """Sums usage; becomes ``None`` if any call did not report usage (never fabricated)."""

    def __init__(self) -> None:
        self.prompt = 0
        self.completion = 0
        self.known = True
        self.calls = 0

    def add(self, usage: LLMUsage | None) -> None:
        self.calls += 1
        if usage is None:
            self.known = False
            return
        self.prompt += usage.prompt_tokens
        self.completion += usage.completion_tokens

    def total(self) -> LLMUsage | None:
        if not self.known or self.calls == 0:
            return None
        return LLMUsage(
            prompt_tokens=self.prompt,
            completion_tokens=self.completion,
            total_tokens=self.prompt + self.completion,
        )


async def run_agent(
    *,
    provider: LLMProvider,
    model: str,
    system: str,
    task: str,
    tools: list[AgentTool],
    max_steps: int,
    max_tokens: int,
    temperature: float | None,
    settings: Settings,
    emit_log: LogEmitter,
    sources: SourceRegistry,
) -> AgentRunResult:
    """Run the agent loop to a final answer or the step limit."""
    by_name = {tool.name: tool for tool in tools}
    specs = [
        ToolSpec(name=tool.name, description=tool.description, parameters=tool.parameters)
        for tool in tools
    ]
    messages = [AgentMessage(role=AgentRole.USER, content=task)]
    steps: list[dict[str, Any]] = []
    usage = _UsageTotal()
    last_text = ""
    last_model = model
    for step in range(1, max_steps + 1):
        started = time.perf_counter()
        response = await provider.generate_with_tools(
            ToolCallingRequest(
                model=model,
                system=system,
                messages=messages,
                tools=specs,
                sources=list(sources.sources),
                max_tokens=max_tokens,
                temperature=temperature,
            )
        )
        model_ms = _elapsed_ms(started)
        usage.add(response.usage)
        last_model = response.model
        last_text = response.text or last_text
        if not response.tool_calls:
            steps.append(
                {
                    "step": step,
                    "type": STEP_ANSWER,
                    "duration_ms": model_ms,
                    "text_preview": truncate(response.text, settings.agent_step_preview_chars),
                }
            )
            await emit_log(LOG_INFO, f"Step {step}: final answer ({model_ms:.0f} ms)")
            return AgentRunResult(
                text=response.text,
                model=response.model,
                finish_reason=response.finish_reason,
                steps=steps,
                usage=usage.total(),
                model_calls=step,
            )
        messages.append(
            AgentMessage(
                role=AgentRole.ASSISTANT, content=response.text, tool_calls=response.tool_calls
            )
        )
        results: list[ToolResult] = []
        for call in response.tool_calls:
            result, record = await _run_tool(call, by_name, settings)
            record["step"] = step
            steps.append(record)
            results.append(result)
            status = "error" if result.is_error else "ok"
            await emit_log(
                LOG_WARNING if result.is_error else LOG_INFO,
                f"Step {step}: tool {call.name}({record['arguments_preview']}) -> {status} "
                f"in {record['duration_ms']:.0f} ms: {record['result_preview']}",
            )
        messages.append(AgentMessage(role=AgentRole.TOOL, tool_results=results))
    await emit_log(LOG_WARNING, f"Agent reached its step limit ({max_steps}) without an answer")
    return AgentRunResult(
        text=last_text or MAX_STEPS_ANSWER.format(max_steps=max_steps),
        model=last_model,
        finish_reason=MAX_STEPS_FINISH_REASON,
        steps=steps,
        usage=usage.total(),
        model_calls=max_steps,
    )


async def _run_tool(
    call: ToolCall, by_name: dict[str, AgentTool], settings: Settings
) -> tuple[ToolResult, dict[str, Any]]:
    """Execute one tool call; every failure becomes an error result for the model."""
    started = time.perf_counter()
    tool = by_name.get(call.name)
    is_error = True
    if tool is None:
        content = f"Unknown tool '{call.name}'. Available tools: {', '.join(by_name) or 'none'}"
    else:
        try:
            content = await asyncio.wait_for(
                tool.call(dict(call.arguments)), timeout=settings.agent_tool_timeout_seconds
            )
            is_error = False
        except TimeoutError:
            content = f"Tool '{call.name}' timed out after {settings.agent_tool_timeout_seconds:g}s"
        except (ToolError, AppError) as exc:
            content = f"Tool '{call.name}' failed: {exc.message}"
        except Exception as exc:  # a tool bug must not crash the agent
            _logger.warning("agent_tool_unexpected_error", tool=call.name, exc_info=exc)
            content = f"Tool '{call.name}' failed unexpectedly"
    content = truncate(str(content), settings.agent_tool_result_max_chars)
    record: dict[str, Any] = {
        "type": STEP_TOOL_CALL,
        "tool": call.name,
        "call_id": call.id,
        "arguments_preview": preview_arguments(call.arguments, settings.agent_step_preview_chars),
        "result_preview": preview_result(content, settings.agent_step_preview_chars),
        "is_error": is_error,
        "duration_ms": _elapsed_ms(started),
    }
    result = ToolResult(call_id=call.id, name=call.name, content=content, is_error=is_error)
    return result, record


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * _MS_PER_SECOND, 3)
