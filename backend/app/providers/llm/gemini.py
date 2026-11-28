"""Google Gemini LLM provider (``generateContent`` REST API)."""

from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ProviderError
from app.providers.gemini_http import DEFAULT_RETRY_BASE_DELAY_SECONDS, GeminiClient
from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse, LLMUsage

GEMINI_PROVIDER_ID = "gemini"
_DISPLAY_NAME = "Google Gemini"
_GENERATE_METHOD = "generateContent"
_ROLE_MAP = {"user": "user", "assistant": "model"}


class GeminiLLMProvider(LLMProvider):
    """Generates answers with Gemini. Configured only when ``RAGFORGE_GEMINI_API_KEY`` is set."""

    provider_id = GEMINI_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = False
    supports_temperature = True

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
        payload = await self._client.post(request.model, _GENERATE_METHOD, _build_body(request))
        return _parse_response(payload, request.model)


def _build_body(request: LLMRequest) -> dict[str, Any]:
    """Map an :class:`LLMRequest` onto the Gemini request schema."""
    generation_config: dict[str, Any] = {"maxOutputTokens": request.max_tokens}
    if request.temperature is not None:
        generation_config["temperature"] = request.temperature
    return {
        "systemInstruction": {"parts": [{"text": request.system}]},
        "contents": [
            {"role": _ROLE_MAP.get(message.role, "user"), "parts": [{"text": message.content}]}
            for message in request.messages
        ],
        "generationConfig": generation_config,
    }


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
