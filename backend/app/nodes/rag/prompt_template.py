"""``rag.prompt_template``: renders the question and retrieved sources into a prompt."""

from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import ValidationFailedError
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeResult,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
)
from app.nodes.values import RetrievalResult
from app.rag.prompt_builder import (
    DEFAULT_NO_ANSWER_TEXT,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_TEMPLATE,
    NoAnswerBehavior,
    TemplateError,
    build_prompt,
    validate_template,
)

PROMPT_TEMPLATE_NODE_TYPE = "rag.prompt_template"
QUESTION_INPUT = "question"
RETRIEVAL_INPUT = "retrieval"
PROMPT_OUTPUT = "prompt"
INVALID_TEMPLATE_CODE = "invalid_prompt_template"
TEMPLATE_FIELD = "template"
MAX_PROMPT_TEXT_CHARS = 20_000


class PromptTemplateConfig(NodeConfig):
    """Prompt configuration. ``template`` may use ``{question}`` and ``{context}``."""

    system_prompt: str = Field(default=DEFAULT_SYSTEM_PROMPT, max_length=MAX_PROMPT_TEXT_CHARS)
    template: str = Field(default=DEFAULT_TEMPLATE, min_length=1, max_length=MAX_PROMPT_TEXT_CHARS)
    no_answer_behavior: NoAnswerBehavior = NoAnswerBehavior.REFUSE
    no_answer_text: str = Field(
        default=DEFAULT_NO_ANSWER_TEXT, min_length=1, max_length=MAX_PROMPT_TEXT_CHARS
    )


class PromptTemplateNode(NodeHandler):
    """Keeps system instructions separate from retrieved (untrusted) context."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=PROMPT_TEMPLATE_NODE_TYPE,
        display_name="Prompt Template",
        category=NodeCategory.PROMPTS,
        description=(
            "Builds the model prompt from the question and retrieved sources, with "
            "prompt-injection-aware delimiting and configurable no-answer behavior."
        ),
        inputs=[
            PortSpec(name=QUESTION_INPUT, type=PortType.TEXT, label="Question"),
            PortSpec(
                name=RETRIEVAL_INPUT, type=PortType.RETRIEVAL, label="Retrieval", required=False
            ),
        ],
        outputs=[PortSpec(name=PROMPT_OUTPUT, type=PortType.PROMPT, label="Prompt")],
    )
    config_model: ClassVar[type[NodeConfig]] = PromptTemplateConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """Validate template variables."""
        assert isinstance(config, PromptTemplateConfig)  # noqa: S101
        try:
            validate_template(config.template)
        except TemplateError as exc:
            return [
                ValidationIssue(code=INVALID_TEMPLATE_CODE, message=str(exc), field=TEMPLATE_FIELD)
            ]
        return []

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Render the prompt value."""
        assert isinstance(config, PromptTemplateConfig)  # noqa: S101
        raw_retrieval = inputs.get(RETRIEVAL_INPUT)
        retrieval = (
            RetrievalResult.model_validate(raw_retrieval) if raw_retrieval is not None else None
        )
        try:
            prompt = build_prompt(
                question=str(inputs[QUESTION_INPUT]),
                retrieval=retrieval,
                system_prompt=config.system_prompt,
                template=config.template,
                no_answer_behavior=config.no_answer_behavior,
                no_answer_text=config.no_answer_text,
            )
        except TemplateError as exc:
            raise ValidationFailedError(str(exc)) from None
        return NodeResult(outputs={PROMPT_OUTPUT: prompt.model_dump(mode="json")})
