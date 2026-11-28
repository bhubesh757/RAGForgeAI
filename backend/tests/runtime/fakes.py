"""TEST-ONLY node handlers used to exercise runtime paths deterministically.

``FAKE_RAG_NODE_HANDLERS`` mimic the RAG node contract (docs/contracts.md §3) so the
runtime and playground can be tested without real retrieval/LLM providers.
"""

import asyncio
import uuid
from collections import defaultdict
from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import ProviderError, ValidationFailedError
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
)
from app.nodes.values import (
    AnswerValue,
    CitationSource,
    KnowledgeBaseRef,
    PromptMessage,
    PromptValue,
)

_TEXT_IN = PortSpec(name="text", type=PortType.TEXT, label="Text")
_TEXT_OUT = PortSpec(name="text", type=PortType.TEXT, label="Text")


class EmptyConfig(NodeConfig):
    """No configuration."""


class FailConfig(NodeConfig):
    """Failure message."""

    message: str = "boom"


class FailNode(NodeHandler):
    """Always fails with a non-retryable error."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.fail",
        display_name="Fail",
        category=NodeCategory.LOGIC,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[_TEXT_OUT],
        max_retries=3,
    )
    config_model: ClassVar[type[NodeConfig]] = FailConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FailConfig)
        raise ValidationFailedError(config.message)


class CrashNode(NodeHandler):
    """Raises an unexpected (non-AppError) exception."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.crash",
        display_name="Crash",
        category=NodeCategory.LOGIC,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[_TEXT_OUT],
    )
    config_model: ClassVar[type[NodeConfig]] = EmptyConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        raise RuntimeError("secret internal detail")


class FlakyConfig(NodeConfig):
    """Number of provider failures before succeeding."""

    failures: int = 2


FLAKY_CALLS: dict[uuid.UUID, int] = defaultdict(int)


class FlakyNode(NodeHandler):
    """Fails with a retryable ProviderError ``failures`` times per run, then succeeds."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.flaky",
        display_name="Flaky",
        category=NodeCategory.MODELS,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[_TEXT_OUT],
        max_retries=2,
    )
    config_model: ClassVar[type[NodeConfig]] = FlakyConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FlakyConfig)
        FLAKY_CALLS[ctx.run_id] += 1
        if FLAKY_CALLS[ctx.run_id] <= config.failures:
            raise ProviderError("upstream unavailable")
        return NodeResult(outputs={"text": inputs["text"]})


class SleepConfig(NodeConfig):
    """Seconds to sleep."""

    seconds: float = 0.0


class SleepNode(NodeHandler):
    """Sleeps, then echoes its input (uses the default node timeout)."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.sleep",
        display_name="Sleep",
        category=NodeCategory.LOGIC,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[_TEXT_OUT],
    )
    config_model: ClassVar[type[NodeConfig]] = SleepConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, SleepConfig)
        await ctx.emit_log("info", f"sleeping {config.seconds}s")
        await asyncio.sleep(config.seconds)
        return NodeResult(outputs={"text": inputs["text"]})


class TimedSleepNode(SleepNode):
    """Like ``test.sleep`` but with its own short definition timeout."""

    definition: ClassVar[NodeDefinition] = SleepNode.definition.model_copy(
        update={"type": "test.timed_sleep", "timeout_seconds": 0.2}
    )


class SecretConfig(NodeConfig):
    """Config with a declared secret field."""

    credential: str = "cred-value"


class SecretNode(NodeHandler):
    """Emits a payload containing secret-looking keys."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.secret",
        display_name="Secret",
        category=NodeCategory.LOGIC,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[PortSpec(name="data", type=PortType.ANY, label="Data")],
        secret_config_fields=["credential"],
    )
    config_model: ClassVar[type[NodeConfig]] = SecretConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, SecretConfig)
        return NodeResult(
            outputs={
                "data": {
                    "api_key": "sk-live-123",
                    "credential": config.credential,
                    "nested": {"access_token": "tok-456"},
                    "max_tokens": 64,
                    "visible": inputs["text"],
                }
            },
            metrics=NodeMetrics(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )


class BadOutputNode(NodeHandler):
    """Returns an output port it does not declare."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.bad_output",
        display_name="Bad output",
        category=NodeCategory.LOGIC,
        description="test",
        inputs=[_TEXT_IN],
        outputs=[_TEXT_OUT],
    )
    config_model: ClassVar[type[NodeConfig]] = EmptyConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        return NodeResult(outputs={"undeclared": "x"})


class SemanticConfig(NodeConfig):
    """Whether semantic validation passes."""

    ok: bool = True


class SemanticNode(NodeHandler):
    """Has a node-specific validate() hook."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.semantic",
        display_name="Semantic",
        category=NodeCategory.LOGIC,
        description="test",
        outputs=[_TEXT_OUT],
    )
    config_model: ClassVar[type[NodeConfig]] = SemanticConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        assert isinstance(config, SemanticConfig)
        if config.ok:
            return []
        return [
            ValidationIssue(
                code="semantic_failure", message="referenced resource missing", field="ok"
            )
        ]

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        return NodeResult(outputs={"text": "semantic"})


class OptionalInputNode(NodeHandler):
    """Two inputs, the second optional; concatenates what it receives."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="test.optional",
        display_name="Optional",
        category=NodeCategory.TRANSFORM,
        description="test",
        inputs=[
            _TEXT_IN,
            PortSpec(name="extra", type=PortType.TEXT, label="Extra", required=False),
        ],
        outputs=[_TEXT_OUT],
    )
    config_model: ClassVar[type[NodeConfig]] = EmptyConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        return NodeResult(outputs={"text": inputs["text"] + inputs.get("extra", "")})


# --- Fake RAG nodes (same type ids and ports as the real ones) -------------------------


class FakeKnowledgeBaseConfig(NodeConfig):
    """KB selection."""

    knowledge_base_id: uuid.UUID


class FakeKnowledgeBaseNode(NodeHandler):
    """Fake ``rag.knowledge_base``."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="rag.knowledge_base",
        display_name="Knowledge Base",
        category=NodeCategory.KNOWLEDGE,
        description="fake",
        outputs=[PortSpec(name="knowledge_base", type=PortType.KNOWLEDGE_BASE, label="KB")],
    )
    config_model: ClassVar[type[NodeConfig]] = FakeKnowledgeBaseConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FakeKnowledgeBaseConfig)
        ref = KnowledgeBaseRef(knowledge_base_id=config.knowledge_base_id, name="fake")
        return NodeResult(outputs={"knowledge_base": ref.model_dump(mode="json")})


class FakeRetrieverConfig(NodeConfig):
    """Retriever settings."""

    top_k: int = 5
    score_threshold: float = 0.0
    metadata_filter: dict[str, Any] = Field(default_factory=dict)


class FakeRetrieverNode(NodeHandler):
    """Fake ``rag.retriever`` (no chunks)."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="rag.retriever",
        display_name="Retriever",
        category=NodeCategory.RETRIEVAL,
        description="fake",
        inputs=[
            PortSpec(name="query", type=PortType.TEXT, label="Query"),
            PortSpec(name="knowledge_base", type=PortType.KNOWLEDGE_BASE, label="KB"),
        ],
        outputs=[PortSpec(name="retrieval", type=PortType.RETRIEVAL, label="Retrieval")],
    )
    config_model: ClassVar[type[NodeConfig]] = FakeRetrieverConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FakeRetrieverConfig)
        return NodeResult(
            outputs={
                "retrieval": {
                    "query": inputs["query"],
                    "top_k": config.top_k,
                    "score_threshold": config.score_threshold,
                    "chunks": [],
                }
            }
        )


class FakePromptConfig(NodeConfig):
    """Prompt settings."""

    system_prompt: str = "Answer from context."
    template: str = "{question}"
    no_answer_behavior: str = "refuse"
    no_answer_text: str = "I don't know."


class FakePromptNode(NodeHandler):
    """Fake ``rag.prompt_template``."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="rag.prompt_template",
        display_name="Prompt",
        category=NodeCategory.PROMPTS,
        description="fake",
        inputs=[
            PortSpec(name="question", type=PortType.TEXT, label="Question"),
            PortSpec(name="retrieval", type=PortType.RETRIEVAL, label="Retrieval", required=False),
        ],
        outputs=[PortSpec(name="prompt", type=PortType.PROMPT, label="Prompt")],
    )
    config_model: ClassVar[type[NodeConfig]] = FakePromptConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FakePromptConfig)
        prompt = PromptValue(
            system=config.system_prompt,
            messages=[PromptMessage(role="user", content=inputs["question"])],
        )
        return NodeResult(outputs={"prompt": prompt.model_dump(mode="json")})


class FakeLlmConfig(NodeConfig):
    """LLM settings."""

    provider: str = "fake"
    model: str = "fake-model"
    temperature: float = 0.0
    max_tokens: int = 64


class FakeLlmNode(NodeHandler):
    """Fake ``rag.llm``: echoes the question and cites one synthetic source."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type="rag.llm",
        display_name="LLM",
        category=NodeCategory.MODELS,
        description="fake",
        inputs=[PortSpec(name="prompt", type=PortType.PROMPT, label="Prompt")],
        outputs=[
            PortSpec(name="answer", type=PortType.ANSWER, label="Answer"),
            PortSpec(name="text", type=PortType.TEXT, label="Text"),
        ],
    )
    config_model: ClassVar[type[NodeConfig]] = FakeLlmConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        assert isinstance(config, FakeLlmConfig)
        prompt = PromptValue.model_validate(inputs["prompt"])
        if "fail" in prompt.messages[0].content:
            raise ValidationFailedError("fake model refused")
        citation = CitationSource(
            label=1,
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            document_name="fake.txt",
            chunk_index=0,
            score=0.9,
            excerpt="fake excerpt",
        )
        answer = AnswerValue(
            text=f"Answer: {prompt.messages[0].content} [1]",
            citations=[citation],
            provider=config.provider,
            model=config.model,
        )
        return NodeResult(
            outputs={"answer": answer.model_dump(mode="json"), "text": answer.text},
            metrics=NodeMetrics(prompt_tokens=3, completion_tokens=4, total_tokens=7),
        )


FAKE_RAG_NODE_HANDLERS: list[type[NodeHandler]] = [
    FakeKnowledgeBaseNode,
    FakeRetrieverNode,
    FakePromptNode,
    FakeLlmNode,
]

TEST_NODE_HANDLERS: list[type[NodeHandler]] = [
    FailNode,
    CrashNode,
    FlakyNode,
    SleepNode,
    TimedSleepNode,
    SecretNode,
    BadOutputNode,
    SemanticNode,
    OptionalInputNode,
]
