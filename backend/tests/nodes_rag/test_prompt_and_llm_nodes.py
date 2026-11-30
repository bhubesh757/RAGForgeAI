"""Prompt template + LLM nodes: refuse vs answer_anyway, citations, metrics, validation."""

import uuid
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ProviderNotConfiguredError, ValidationFailedError
from app.nodes.contract import ValidationContext, ValidationSeverity
from app.nodes.rag import RAG_NODE_HANDLERS
from app.nodes.rag import llm as llm_node_module
from app.nodes.rag.llm import NO_ANSWER_FINISH_REASON, LLMConfig, LLMNode
from app.nodes.rag.prompt_template import PromptTemplateConfig, PromptTemplateNode
from app.nodes.values import AnswerValue, PromptValue
from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse
from app.providers.llm.local_extractive import ANSWER_PREFIX, LOCAL_EXTRACTIVE_MODEL
from app.rag.prompt_builder import DEFAULT_NO_ANSWER_TEXT, NoAnswerBehavior
from tests.nodes_rag.support import LogSink, make_context
from tests.rag.factories import make_retrieval


async def _prompt(settings: Settings, retrieval: Any, **config: Any) -> dict[str, Any]:
    result = await PromptTemplateNode().execute(
        make_context(settings),
        PromptTemplateConfig(**config),
        {"question": "How long do refunds take?", "retrieval": retrieval},
    )
    return result.outputs["prompt"]


def test_rag_node_definitions_match_contract() -> None:
    types = {handler.definition.type: handler for handler in RAG_NODE_HANDLERS}
    assert set(types) == {
        "rag.knowledge_base",
        "rag.retriever",
        "rag.prompt_template",
        "rag.llm",
        "rag.code_pipeline",
    }
    pipeline = types["rag.code_pipeline"].definition
    assert [(p.name, p.required) for p in pipeline.inputs] == [
        ("query", True),
        ("knowledge_base", False),
    ]
    assert [p.name for p in pipeline.outputs] == ["answer", "text", "retrieval"]
    retriever = types["rag.retriever"].definition
    assert [(p.name, p.type) for p in retriever.inputs] == [
        ("query", "text"),
        ("knowledge_base", "knowledge_base"),
    ]
    prompt = types["rag.prompt_template"].definition
    assert [p.required for p in prompt.inputs] == [True, False]
    llm = types["rag.llm"].definition
    assert [(p.name, p.type) for p in llm.outputs] == [("answer", "answer"), ("text", "text")]
    for handler in RAG_NODE_HANDLERS:
        assert handler.config_model.model_json_schema()["type"] == "object"


async def test_prompt_node_outputs_prompt_value(settings: Settings) -> None:
    retrieval = make_retrieval("Refunds take 5 days.").model_dump(mode="json")
    prompt = PromptValue.model_validate(await _prompt(settings, retrieval))
    assert len(prompt.sources) == 1
    assert "Refunds take 5 days." in prompt.messages[0].content


async def test_prompt_node_rejects_bad_template_at_execution(settings: Settings) -> None:
    with pytest.raises(ValidationFailedError):
        await PromptTemplateNode().execute(
            make_context(settings), PromptTemplateConfig(template="{nope}"), {"question": "q"}
        )


async def test_prompt_node_validate_reports_template_issue(settings: Settings) -> None:
    ctx = ValidationContext(project_id=uuid.uuid4(), session=None, settings=settings)  # type: ignore[arg-type]
    issues = await PromptTemplateNode().validate(ctx, PromptTemplateConfig(template="no vars"))
    assert [issue.field for issue in issues] == ["template"]
    assert await PromptTemplateNode().validate(ctx, PromptTemplateConfig()) == []


async def test_refuse_returns_no_answer_text_without_calling_model(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def must_not_generate(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("model must not be called")

    monkeypatch.setattr(
        "app.providers.llm.local_extractive.LocalExtractiveLLMProvider.generate",
        must_not_generate,
    )
    prompt = await _prompt(settings, make_retrieval().model_dump(mode="json"))
    logs = LogSink()
    result = await LLMNode().execute(
        make_context(settings, logs=logs), LLMConfig(), {"prompt": prompt}
    )
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.text == DEFAULT_NO_ANSWER_TEXT
    assert result.outputs["text"] == DEFAULT_NO_ANSWER_TEXT
    assert answer.finish_reason == NO_ANSWER_FINISH_REASON
    assert answer.citations == []
    assert result.metrics.provider == "local-extractive"
    assert logs.lines


async def test_custom_no_answer_text(settings: Settings) -> None:
    prompt = await _prompt(
        settings, make_retrieval().model_dump(mode="json"), no_answer_text="Not in the docs."
    )
    result = await LLMNode().execute(make_context(settings), LLMConfig(), {"prompt": prompt})
    assert result.outputs["text"] == "Not in the docs."


async def test_answer_anyway_calls_the_model(settings: Settings) -> None:
    prompt = await _prompt(
        settings,
        make_retrieval().model_dump(mode="json"),
        no_answer_behavior=NoAnswerBehavior.ANSWER_ANYWAY,
    )
    result = await LLMNode().execute(make_context(settings), LLMConfig(), {"prompt": prompt})
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.finish_reason != NO_ANSWER_FINISH_REASON
    assert answer.text != DEFAULT_NO_ANSWER_TEXT


async def test_llm_node_answers_with_citations_and_metrics(settings: Settings) -> None:
    retrieval = make_retrieval("Refunds take 5 days.", "Shipping takes 2 days.")
    prompt = await _prompt(settings, retrieval.model_dump(mode="json"))
    result = await LLMNode().execute(make_context(settings), LLMConfig(), {"prompt": prompt})
    answer = AnswerValue.model_validate(result.outputs["answer"])
    assert answer.text.startswith(ANSWER_PREFIX)
    assert [citation.label for citation in answer.citations] == [1, 2]
    assert answer.citations[0].chunk_id == retrieval.chunks[0].chunk_id
    assert result.metrics.model == LOCAL_EXTRACTIVE_MODEL
    assert result.metrics.prompt_tokens is None  # local demo reports no usage


async def test_temperature_unsupported_is_logged(settings: Settings) -> None:
    prompt = await _prompt(settings, make_retrieval("x").model_dump(mode="json"))
    logs = LogSink()
    await LLMNode().execute(
        make_context(settings, logs=logs), LLMConfig(temperature=0.7), {"prompt": prompt}
    )
    assert any(level == "warning" and "temperature" in msg for level, msg in logs.lines)


async def test_llm_node_unconfigured_provider_fails(
    settings: Settings, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    prompt = await _prompt(settings, make_retrieval("x").model_dump(mode="json"))
    with pytest.raises(ProviderNotConfiguredError):
        await LLMNode().execute(
            make_context(settings, session_factory=session_factory),
            LLMConfig(provider="anthropic"),
            {"prompt": prompt},
        )


async def test_llm_node_validation(settings: Settings, db_session: AsyncSession) -> None:
    ctx = ValidationContext(project_id=uuid.uuid4(), session=db_session, settings=settings)
    node = LLMNode()
    assert await node.validate(ctx, LLMConfig()) == []
    [unconfigured] = await node.validate(ctx, LLMConfig(provider="anthropic"))
    assert unconfigured.field == "provider"
    [unknown] = await node.validate(ctx, LLMConfig(provider="nope"))
    assert unknown.code == "llm_provider_unavailable"
    configured = settings.model_copy(update={"anthropic_api_key": SecretStr("k")})
    ctx2 = ValidationContext(project_id=uuid.uuid4(), session=db_session, settings=configured)
    [model_issue] = await node.validate(ctx2, LLMConfig(provider="anthropic", model="gpt-x"))
    assert model_issue.severity is ValidationSeverity.WARNING


class _TemperatureProvider(LLMProvider):
    """Test double that supports temperature and records requests."""

    provider_id = "temperature-test"
    display_name = "Temperature test"
    local_demo = False
    supports_temperature = True

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []

    @property
    def models(self) -> list[str]:
        return ["m"]

    @property
    def default_model(self) -> str:
        return "m"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return LLMResponse(text="Answer [1].", model="m")


async def test_temperature_forwarded_when_supported(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _TemperatureProvider()
    monkeypatch.setattr(llm_node_module, "get_llm_provider", lambda *_args: provider)
    prompt = await _prompt(settings, make_retrieval("x").model_dump(mode="json"))
    logs = LogSink()
    await LLMNode().execute(
        make_context(settings, logs=logs), LLMConfig(temperature=0.4), {"prompt": prompt}
    )
    assert provider.requests[0].temperature == 0.4
    assert not any("temperature" in msg for _level, msg in logs.lines)
