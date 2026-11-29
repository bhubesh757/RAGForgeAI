"""``rag.llm``: generates an answer with citations from a prompt."""

from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import AppError
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeMetrics,
    NodeResult,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)
from app.nodes.rag.log_levels import LOG_INFO, LOG_WARNING
from app.nodes.values import AnswerValue, PromptValue
from app.providers.llm.base import LLMRequest
from app.providers.llm.registry import get_llm_provider
from app.rag.citations import extract_citations
from app.secrets.credentials import project_settings, resolved_settings

LLM_NODE_TYPE = "rag.llm"
PROMPT_INPUT = "prompt"
ANSWER_OUTPUT = "answer"
TEXT_OUTPUT = "text"
NO_ANSWER_FINISH_REASON = "no_context"
PROVIDER_FIELD = "provider"
CREDENTIAL_FIELD = "credential"
INVALID_CREDENTIAL_CODE = "llm_credential_invalid"
MODEL_FIELD = "model"
PROVIDER_UNAVAILABLE_CODE = "llm_provider_unavailable"
UNKNOWN_MODEL_CODE = "llm_model_not_offered"
MIN_TEMPERATURE = 0.0
MAX_TEMPERATURE = 2.0
MAX_OUTPUT_TOKENS_LIMIT = 64_000


class LLMConfig(NodeConfig):
    """Model settings; ``null`` uses the server defaults."""

    provider: str | None = Field(
        default=None, description="LLM provider id (default from settings)"
    )
    model: str | None = Field(default=None, description="Model id (provider default if unset)")
    credential: str | None = Field(
        default=None,
        description="Personal API key id (UUID) or project secret name; unset = automatic",
    )
    temperature: float | None = Field(
        default=None,
        ge=MIN_TEMPERATURE,
        le=MAX_TEMPERATURE,
        description="Sampling temperature, only for providers that support it",
    )
    max_tokens: int | None = Field(
        default=None, ge=1, le=MAX_OUTPUT_TOKENS_LIMIT, description="Maximum output tokens"
    )


class LLMNode(NodeHandler):
    """Calls the configured LLM provider; answers "I don't know" without a call on refuse."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=LLM_NODE_TYPE,
        display_name="LLM",
        category=NodeCategory.MODELS,
        description="Generates an answer from the prompt and maps [n] citations to sources.",
        inputs=[PortSpec(name=PROMPT_INPUT, type=PortType.PROMPT, label="Prompt")],
        outputs=[
            PortSpec(name=ANSWER_OUTPUT, type=PortType.ANSWER, label="Answer"),
            PortSpec(name=TEXT_OUTPUT, type=PortType.TEXT, label="Text"),
        ],
    )
    config_model: ClassVar[type[NodeConfig]] = LLMConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """Check the provider is known and configured, and the model is offered."""
        assert isinstance(config, LLMConfig)  # noqa: S101
        provider_id = config.provider or ctx.settings.default_llm_provider
        try:
            resolved = await project_settings(
                ctx.session, ctx.settings, ctx.project_id, provider_id, config.credential
            )
        except AppError as exc:
            return [
                ValidationIssue(
                    code=INVALID_CREDENTIAL_CODE, message=exc.message, field=CREDENTIAL_FIELD
                )
            ]
        try:
            provider = get_llm_provider(provider_id, resolved)
        except AppError as exc:
            return [
                ValidationIssue(
                    code=PROVIDER_UNAVAILABLE_CODE, message=exc.message, field=PROVIDER_FIELD
                )
            ]
        if config.model is not None and config.model not in provider.models:
            return [
                ValidationIssue(
                    code=UNKNOWN_MODEL_CODE,
                    message=(
                        f"Model '{config.model}' is not offered by provider "
                        f"'{provider.provider_id}'"
                    ),
                    severity=ValidationSeverity.WARNING,
                    field=MODEL_FIELD,
                )
            ]
        return []

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Generate the answer (or return the configured no-answer text)."""
        assert isinstance(config, LLMConfig)  # noqa: S101
        prompt = PromptValue.model_validate(inputs[PROMPT_INPUT])
        provider_id = config.provider or ctx.settings.default_llm_provider
        provider = get_llm_provider(
            provider_id,
            await resolved_settings(
                ctx.session_factory, ctx.settings, ctx.project_id, provider_id, config.credential
            ),
        )
        model = config.model or provider.default_model
        if prompt.no_context and prompt.no_answer_text is not None:
            await ctx.emit_log(
                LOG_INFO, "No sources passed retrieval; returning the no-answer text"
            )
            answer = AnswerValue(
                text=prompt.no_answer_text,
                citations=[],
                provider=provider.provider_id,
                model=model,
                finish_reason=NO_ANSWER_FINISH_REASON,
            )
            return _result(answer, NodeMetrics(provider=provider.provider_id, model=model))
        if config.temperature is not None and not provider.supports_temperature:
            await ctx.emit_log(
                LOG_WARNING,
                f"Provider '{provider.provider_id}' does not support temperature; it was not sent",
            )
        response = await provider.generate(
            LLMRequest(
                model=model,
                system=prompt.system,
                messages=prompt.messages,
                sources=prompt.sources,
                max_tokens=config.max_tokens or ctx.settings.default_max_output_tokens,
                temperature=config.temperature if provider.supports_temperature else None,
            )
        )
        answer = AnswerValue(
            text=response.text,
            citations=extract_citations(response.text, prompt.sources),
            provider=provider.provider_id,
            model=response.model,
            finish_reason=response.finish_reason,
        )
        usage = response.usage
        metrics = NodeMetrics(
            provider=provider.provider_id,
            model=response.model,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            total_tokens=usage.total_tokens if usage else None,
        )
        return _result(answer, metrics)


def _result(answer: AnswerValue, metrics: NodeMetrics) -> NodeResult:
    """Emit the answer on both output ports."""
    return NodeResult(
        outputs={ANSWER_OUTPUT: answer.model_dump(mode="json"), TEXT_OUTPUT: answer.text},
        metrics=metrics,
    )
