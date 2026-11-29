"""Provider tool calling: Gemini / Anthropic request+response mapping, local extractive demo."""

import json
import uuid
from typing import Any, cast

import anthropic
import httpx
import pytest
from anthropic.types import Message
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import ProviderError
from app.nodes.values import CitationSource
from app.providers.llm.anthropic import AnthropicLLMProvider
from app.providers.llm.base import (
    AgentMessage,
    AgentRole,
    ToolCall,
    ToolCallingRequest,
    ToolResult,
    ToolSpec,
)
from app.providers.llm.gemini import GeminiLLMProvider
from app.providers.llm.local_extractive import (
    ANSWER_PREFIX,
    TOOL_RESULTS_PREFIX,
    LocalExtractiveLLMProvider,
)

CALC = ToolSpec(
    name="calculator",
    description="math",
    parameters={"type": "object", "properties": {"expression": {"type": "string"}}},
)


def _conversation(call_id: str, provider_data: dict[str, Any] | None = None) -> ToolCallingRequest:
    return ToolCallingRequest(
        model="m",
        system="SYSTEM",
        messages=[
            AgentMessage(role=AgentRole.USER, content="What is 2+2?"),
            AgentMessage(
                role=AgentRole.ASSISTANT,
                content="Let me calculate.",
                tool_calls=[
                    ToolCall(
                        id=call_id,
                        name="calculator",
                        arguments={"expression": "2+2"},
                        provider_data=provider_data or {},
                    )
                ],
            ),
            AgentMessage(
                role=AgentRole.TOOL,
                tool_results=[ToolResult(call_id=call_id, name="calculator", content="4")],
            ),
        ],
        tools=[CALC],
        max_tokens=128,
        temperature=0.1,
    )


# --- Gemini ------------------------------------------------------------------------------


def _gemini(handler: Any) -> GeminiLLMProvider:
    settings = Settings(gemini_api_key="gemini-test-key-not-real", provider_max_retries=0)
    return GeminiLLMProvider(settings, transport=httpx.MockTransport(handler))


async def test_gemini_maps_function_declarations_calls_and_responses() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "thinking...", "thought": True},
                                {
                                    "functionCall": {
                                        "id": "fc-9",
                                        "name": "calculator",
                                        "args": {"expression": "4*2"},
                                    },
                                    "thoughtSignature": "sig-abc",
                                },
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3},
            },
        )

    provider = _gemini(handler)
    assert provider.supports_tools
    response = await provider.generate_with_tools(
        _conversation("fc-1", {"id": "fc-1", "thoughtSignature": "sig-1"})
    )

    [body] = bodies
    declaration = body["tools"][0]["functionDeclarations"][0]
    assert declaration == {
        "name": "calculator",
        "description": "math",
        "parametersJsonSchema": CALC.parameters,
    }
    assert body["systemInstruction"]["parts"][0]["text"] == "SYSTEM"
    assert body["generationConfig"] == {
        "maxOutputTokens": 128 + 2048,
        "temperature": 0.1,
        "thinkingConfig": {"thinkingLevel": "low"},
    }
    user, model, tool = body["contents"]
    assert user == {"role": "user", "parts": [{"text": "What is 2+2?"}]}
    assert model["role"] == "model"
    assert model["parts"][0] == {"text": "Let me calculate."}
    assert model["parts"][1] == {
        "functionCall": {"name": "calculator", "args": {"expression": "2+2"}, "id": "fc-1"},
        "thoughtSignature": "sig-1",
    }
    assert tool == {
        "role": "user",
        "parts": [
            {"functionResponse": {"id": "fc-1", "name": "calculator", "response": {"result": "4"}}}
        ],
    }

    assert response.text == ""  # thought parts are not answer text
    [call] = response.tool_calls
    assert (call.id, call.name, call.arguments) == ("fc-9", "calculator", {"expression": "4*2"})
    assert call.provider_data == {"id": "fc-9", "thoughtSignature": "sig-abc"}
    assert response.usage is not None
    assert response.usage.total_tokens == 10


async def test_gemini_generated_call_ids_are_not_echoed_and_errors_mapped() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"functionCall": {"name": "calculator"}}]}}]
            },
        )

    provider = _gemini(handler)
    request = _conversation("gemini-call-abc")
    request.messages[2].tool_results[0].is_error = True
    response = await provider.generate_with_tools(request)
    part = bodies[0]["contents"][2]["parts"][0]["functionResponse"]
    assert "id" not in part
    assert part["response"] == {"error": "4"}
    [call] = response.tool_calls
    assert call.id.startswith("gemini-call-")
    assert call.arguments == {}


async def test_gemini_final_text_and_empty_response() -> None:
    replies = [
        {"candidates": [{"content": {"parts": [{"text": "It is 4."}]}, "finishReason": "STOP"}]},
        {"candidates": [{"content": {"parts": []}, "finishReason": "MALFORMED_FUNCTION_CALL"}]},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=replies.pop(0))

    provider = _gemini(handler)
    no_tools = ToolCallingRequest(
        model="m",
        system="s",
        messages=[AgentMessage(role=AgentRole.USER, content="hi")],
        max_tokens=10,
    )
    response = await provider.generate_with_tools(no_tools)
    assert (response.text, response.tool_calls, response.finish_reason) == ("It is 4.", [], "STOP")
    with pytest.raises(ProviderError, match="MALFORMED_FUNCTION_CALL"):
        await provider.generate_with_tools(no_tools)


# --- Anthropic ---------------------------------------------------------------------------


class _FakeMessages:
    def __init__(self, result: Message) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Message:
        self.calls.append(kwargs)
        return self.result


class _FakeClient:
    def __init__(self, result: Message) -> None:
        self.messages = _FakeMessages(result)


def _anthropic(
    settings: Settings, content: list[dict[str, Any]], stop_reason: str
) -> tuple[AnthropicLLMProvider, _FakeClient]:
    message = Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 20, "output_tokens": 8},
        }
    )
    client = _FakeClient(message)
    configured = settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test")})
    provider = AnthropicLLMProvider(configured, client=cast(anthropic.AsyncAnthropic, client))
    return provider, client


async def test_anthropic_maps_tool_use_and_tool_result(settings: Settings) -> None:
    provider, client = _anthropic(
        settings,
        [
            {"type": "text", "text": "Checking."},
            {
                "type": "tool_use",
                "id": "toolu_2",
                "name": "calculator",
                "input": {"expression": "9"},
            },
        ],
        "tool_use",
    )
    assert provider.supports_tools
    response = await provider.generate_with_tools(_conversation("toolu_1"))
    [call_kwargs] = client.messages.calls
    assert call_kwargs["tools"] == [
        {"name": "calculator", "description": "math", "input_schema": CALC.parameters}
    ]
    assert call_kwargs["system"] == "SYSTEM"
    assert "temperature" not in call_kwargs
    assert call_kwargs["messages"] == [
        {"role": "user", "content": "What is 2+2?"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Let me calculate."},
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "calculator",
                    "input": {"expression": "2+2"},
                },
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "toolu_1", "content": "4", "is_error": False}
            ],
        },
    ]
    assert response.text == "Checking."
    [call] = response.tool_calls
    assert (call.id, call.name, call.arguments) == ("toolu_2", "calculator", {"expression": "9"})
    assert response.finish_reason == "tool_use"
    assert response.usage is not None
    assert response.usage.total_tokens == 28


async def test_anthropic_refusal_and_empty_are_errors(settings: Settings) -> None:
    provider, _ = _anthropic(settings, [{"type": "text", "text": "no"}], "refusal")
    with pytest.raises(ProviderError, match="declined"):
        await provider.generate_with_tools(_conversation("t"))
    provider, _ = _anthropic(settings, [], "max_tokens")
    with pytest.raises(ProviderError, match="neither text nor a tool call"):
        await provider.generate_with_tools(_conversation("t"))


# --- Local extractive --------------------------------------------------------------------

KB_TOOL = ToolSpec(name="knowledge_base_search", description="kb", parameters={"type": "object"})


async def test_local_extractive_searches_once_then_answers_with_citations() -> None:
    provider = LocalExtractiveLLMProvider()
    first = await provider.generate_with_tools(
        ToolCallingRequest(
            model="extractive-v1",
            system="s",
            messages=[AgentMessage(role=AgentRole.USER, content="When is the office open?")],
            tools=[KB_TOOL, CALC],
            max_tokens=10,
        )
    )
    [call] = first.tool_calls
    assert call.name == "knowledge_base_search"
    assert call.arguments == {"query": "When is the office open?"}

    source = CitationSource(
        label=1,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_name="office.txt",
        chunk_index=0,
        score=0.9,
        excerpt="Open nine to five.",
    )
    second = await provider.generate_with_tools(
        ToolCallingRequest(
            model="extractive-v1",
            system="s",
            messages=[
                AgentMessage(role=AgentRole.USER, content="When is the office open?"),
                AgentMessage(role=AgentRole.ASSISTANT, tool_calls=[call]),
                AgentMessage(
                    role=AgentRole.TOOL,
                    tool_results=[
                        ToolResult(call_id=call.id, name=call.name, content="<sources>…")
                    ],
                ),
            ],
            tools=[KB_TOOL],
            sources=[source],
            max_tokens=10,
        )
    )
    assert second.tool_calls == []
    assert second.text == f"{ANSWER_PREFIX}\n- Open nine to five. [1]"


async def test_local_extractive_without_kb_tool_lists_results() -> None:
    provider = LocalExtractiveLLMProvider()
    response = await provider.generate_with_tools(_conversation("c1"))
    assert response.text.startswith(TOOL_RESULTS_PREFIX)
    assert "calculator: 4" in response.text
