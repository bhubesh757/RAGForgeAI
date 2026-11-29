"""Fake tool-calling provider for orchestration tests."""

from collections.abc import Callable

from app.providers.llm.base import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    ToolCallingRequest,
    ToolCallingResponse,
)

Script = Callable[[ToolCallingRequest], ToolCallingResponse]


class ScriptedProvider(LLMProvider):
    """Returns scripted responses in order and records every request."""

    provider_id = "scripted"
    display_name = "Scripted"
    local_demo = False
    supports_temperature = True
    supports_tools = True

    def __init__(
        self,
        responses: list[ToolCallingResponse | Script],
        *,
        route_reply: str = "",
    ) -> None:
        self.responses = list(responses)
        self.requests: list[ToolCallingRequest] = []
        self.generate_requests: list[LLMRequest] = []
        self.route_reply = route_reply

    @property
    def models(self) -> list[str]:
        return ["m1"]

    @property
    def default_model(self) -> str:
        return "m1"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.generate_requests.append(request)
        return LLMResponse(text=self.route_reply, model="m1")

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        self.requests.append(request)
        item = (
            self.responses.pop(0)
            if self.responses
            else ToolCallingResponse(text="done", model="m1")
        )
        return item(request) if callable(item) else item


def usage(prompt: int = 10, completion: int = 5) -> LLMUsage:
    return LLMUsage(
        prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion
    )
