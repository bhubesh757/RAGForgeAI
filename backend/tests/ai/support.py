"""A scripted (non-demo) LLM provider for AI builder / Copilot tests."""

from collections.abc import Callable
from typing import Any

import pytest

from app.providers.llm.base import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ToolCallingRequest,
    ToolCallingResponse,
)

ToolScript = Callable[[ToolCallingRequest], ToolCallingResponse]


class FakeProvider(LLMProvider):
    """Returns queued texts / tool-calling responses and records every request."""

    provider_id = "fake"
    display_name = "Fake"
    local_demo = False
    supports_temperature = True

    def __init__(
        self,
        texts: list[str] | None = None,
        tool_responses: list[ToolCallingResponse | ToolScript] | None = None,
        *,
        supports_tools: bool = True,
    ) -> None:
        self.texts = list(texts or [])
        self.tool_responses = list(tool_responses or [])
        self.requests: list[LLMRequest] = []
        self.tool_requests: list[ToolCallingRequest] = []
        self.supports_tools = supports_tools

    @property
    def models(self) -> list[str]:
        return ["fake-1"]

    @property
    def default_model(self) -> str:
        return "fake-1"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        text = self.texts.pop(0) if self.texts else "{}"
        return LLMResponse(text=text, model="fake-1")

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        self.tool_requests.append(request)
        item = (
            self.tool_responses.pop(0)
            if self.tool_responses
            else ToolCallingResponse(text="done", model="fake-1")
        )
        return item(request) if callable(item) else item


def use_provider(monkeypatch: pytest.MonkeyPatch, provider: LLMProvider) -> None:
    """Make ``app.ai.llm.select_model`` pick ``provider``."""

    async def _fake(*_args: Any, **_kwargs: Any) -> LLMProvider:
        return provider

    monkeypatch.setattr("app.ai.llm.auto_llm_provider", _fake)
