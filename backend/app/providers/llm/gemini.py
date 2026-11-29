"""Google Gemini LLM provider (``generateContent`` REST API)."""

import uuid
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ProviderError
from app.providers.gemini_http import DEFAULT_RETRY_BASE_DELAY_SECONDS, GeminiClient
from app.providers.llm.base import (
    AgentMessage,
    AgentRole,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    ToolCall,
    ToolCallingRequest,
    ToolCallingResponse,
)

GEMINI_PROVIDER_ID = "gemini"
_DISPLAY_NAME = "Google Gemini"
_GENERATE_METHOD = "generateContent"
_ROLE_MAP = {"user": "user", "assistant": "model"}
_USER_ROLE = "user"
_MODEL_ROLE = "model"
_THOUGHT_SIGNATURE = "thoughtSignature"
_CALL_ID_PREFIX = "gemini-call-"
_CALL_ID_HEX_CHARS = 12


class GeminiLLMProvider(LLMProvider):
    """Generates answers with Gemini. Configured only when ``RAGFORGE_GEMINI_API_KEY`` is set."""

    provider_id = GEMINI_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = False
    supports_temperature = True
    supports_tools = True

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_base_delay_seconds: float = DEFAULT_RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        """Create the provider; ``transport``/``retry_base_delay_seconds`` are for tests."""
        self._client = GeminiClient(
            settings,
            purpose="LLM",
            transport=transport,
            retry_base_delay_seconds=retry_base_delay_seconds,
        )
        self._default_model = settings.gemini_model
        self._thinking_level = settings.gemini_thinking_level
        self._thinking_headroom = settings.gemini_thinking_headroom_tokens
        self._models = list(dict.fromkeys([settings.gemini_model, *settings.gemini_models]))

    @property
    def models(self) -> list[str]:
        """Selectable Gemini models (default first)."""
        return self._models

    @property
    def default_model(self) -> str:
        """Model used when none is chosen."""
        return self._default_model

    @property
    def configured(self) -> bool:
        """True when an API key is set."""
        return self._client.configured

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate an answer; system instructions go in ``systemInstruction``."""
        body = self._with_thinking(_build_body(request))
        payload = await self._client.post(request.model, _GENERATE_METHOD, body)
        return _parse_response(payload, request.model)

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        """One turn with ``functionDeclarations``; returns text and/or ``functionCall`` parts."""
        body = self._with_thinking(build_tool_calling_body(request))
        payload = await self._client.post(request.model, _GENERATE_METHOD, body)
        return parse_tool_calling_response(payload, request.model)

    def _with_thinking(self, body: dict[str, Any]) -> dict[str, Any]:
        """Reserve thinking headroom on top of the answer budget and set the thinking level."""
        config = body["generationConfig"]
        config["maxOutputTokens"] = config["maxOutputTokens"] + self._thinking_headroom
        if self._thinking_level:
            config["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        return body


def _build_body(request: LLMRequest) -> dict[str, Any]:
    """Map an :class:`LLMRequest` onto the Gemini request schema."""
    generation_config = _generation_config(request.max_tokens, request.temperature)
    return {
        "systemInstruction": {"parts": [{"text": request.system}]},
        "contents": [
            {"role": _ROLE_MAP.get(message.role, "user"), "parts": [{"text": message.content}]}
            for message in request.messages
        ],
        "generationConfig": generation_config,
    }


def _generation_config(max_tokens: int, temperature: float | None) -> dict[str, Any]:
    config: dict[str, Any] = {"maxOutputTokens": max_tokens}
    if temperature is not None:
        config["temperature"] = temperature
    return config


def _agent_content(message: AgentMessage) -> dict[str, Any]:
    """Map one provider-neutral message onto a Gemini ``Content``."""
    if message.role is AgentRole.TOOL:
        return {
            "role": _USER_ROLE,
            "parts": [
                {
                    "functionResponse": {
                        **({"id": result.call_id} if _is_gemini_id(result.call_id) else {}),
                        "name": result.name,
                        "response": {"error" if result.is_error else "result": result.content},
                    }
                }
                for result in message.tool_results
            ],
        }
    parts: list[dict[str, Any]] = []
    if message.content:
        parts.append({"text": message.content})
    for call in message.tool_calls:
        function_call: dict[str, Any] = {"name": call.name, "args": call.arguments}
        if "id" in call.provider_data:
            function_call["id"] = call.provider_data["id"]
        part: dict[str, Any] = {"functionCall": function_call}
        if _THOUGHT_SIGNATURE in call.provider_data:
            part[_THOUGHT_SIGNATURE] = call.provider_data[_THOUGHT_SIGNATURE]
        parts.append(part)
    role = _MODEL_ROLE if message.role is AgentRole.ASSISTANT else _USER_ROLE
    return {"role": role, "parts": parts or [{"text": ""}]}


def _is_gemini_id(call_id: str) -> bool:
    """Ids we generated locally are not echoed to Gemini (it did not issue them)."""
    return not call_id.startswith(_CALL_ID_PREFIX)


def build_tool_calling_body(request: ToolCallingRequest) -> dict[str, Any]:
    """Map a :class:`ToolCallingRequest` onto the Gemini request schema."""
    body: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": request.system}]},
        "contents": [_agent_content(message) for message in request.messages],
        "generationConfig": _generation_config(request.max_tokens, request.temperature),
    }
    if request.tools:
        body["tools"] = [
            {
                "functionDeclarations": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "parametersJsonSchema": tool.parameters,
                    }
                    for tool in request.tools
                ]
            }
        ]
    return body


def parse_tool_calling_response(
    payload: dict[str, Any], requested_model: str
) -> ToolCallingResponse:
    """Extract text (thought parts excluded) and ``functionCall`` parts."""
    block_reason = (payload.get("promptFeedback") or {}).get("blockReason")
    if block_reason:
        raise ProviderError(f"Gemini blocked the prompt ({block_reason})")
    try:
        candidate = payload["candidates"][0]
        parts = (candidate.get("content") or {}).get("parts") or []
        finish_reason = candidate.get("finishReason")
        texts: list[str] = []
        calls: list[ToolCall] = []
        for part in parts:
            if "functionCall" in part:
                calls.append(_tool_call(part))
            elif not part.get("thought"):
                texts.append(str(part.get("text", "")))
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ProviderError("Gemini returned a malformed response") from None
    text = "".join(texts).strip()
    if not text and not calls:
        reason = f" ({finish_reason})" if finish_reason else ""
        raise ProviderError(f"Gemini returned neither text nor a tool call{reason}")
    return ToolCallingResponse(
        text=text,
        tool_calls=calls,
        model=str(payload.get("modelVersion") or requested_model),
        finish_reason=str(finish_reason) if finish_reason else None,
        usage=_parse_usage(payload.get("usageMetadata")),
    )


def _tool_call(part: dict[str, Any]) -> ToolCall:
    """Build a :class:`ToolCall`, keeping Gemini's id / thought signature for the echo."""
    function_call = part["functionCall"]
    name = function_call["name"]
    args = function_call.get("args") or {}
    if not isinstance(name, str) or not isinstance(args, dict):
        raise TypeError("malformed functionCall")
    provider_data: dict[str, Any] = {}
    gemini_id = function_call.get("id")
    if isinstance(gemini_id, str) and gemini_id:
        provider_data["id"] = gemini_id
    if isinstance(part.get(_THOUGHT_SIGNATURE), str):
        provider_data[_THOUGHT_SIGNATURE] = part[_THOUGHT_SIGNATURE]
    call_id = gemini_id or f"{_CALL_ID_PREFIX}{uuid.uuid4().hex[:_CALL_ID_HEX_CHARS]}"
    return ToolCall(id=call_id, name=name, arguments=args, provider_data=provider_data)


def _parse_response(payload: dict[str, Any], requested_model: str) -> LLMResponse:
    """Extract text, finish reason and usage; blocked or empty outputs are errors."""
    block_reason = (payload.get("promptFeedback") or {}).get("blockReason")
    if block_reason:
        raise ProviderError(f"Gemini blocked the prompt ({block_reason})")
    try:
        candidate = payload["candidates"][0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(str(part.get("text", "")) for part in parts).strip()
        finish_reason = candidate.get("finishReason")
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ProviderError("Gemini returned a malformed response") from None
    if not text:
        reason = f" ({finish_reason})" if finish_reason else ""
        raise ProviderError(f"Gemini returned no text{reason}")
    return LLMResponse(
        text=text,
        model=str(payload.get("modelVersion") or requested_model),
        finish_reason=str(finish_reason) if finish_reason else None,
        usage=_parse_usage(payload.get("usageMetadata")),
    )


def _parse_usage(usage: Any) -> LLMUsage | None:
    """Token usage when fully reported, else ``None`` (never fabricated)."""
    if not isinstance(usage, dict):
        return None
    prompt = usage.get("promptTokenCount")
    completion = usage.get("candidatesTokenCount")
    if not isinstance(prompt, int) or not isinstance(completion, int):
        return None
    total = usage.get("totalTokenCount")
    return LLMUsage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total if isinstance(total, int) else prompt + completion,
    )
