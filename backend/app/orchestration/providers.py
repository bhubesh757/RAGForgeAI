"""LLM provider resolution for orchestration nodes (project credentials via app.secrets)."""

from app.core.errors import AppError
from app.nodes.contract import (
    NodeExecutionContext,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)
from app.providers.llm.base import LLMProvider
from app.providers.llm.registry import get_llm_provider
from app.secrets.credentials import (
    PROVIDER_SECRET_NAMES,
    llm_provider_for_project,
    project_settings,
)

PROVIDER_FIELD = "provider"
MODEL_FIELD = "model"
CREDENTIAL_FIELD = "credential"
PROVIDER_UNAVAILABLE_CODE = "llm_provider_unavailable"
INVALID_CREDENTIAL_CODE = "llm_credential_invalid"
UNKNOWN_MODEL_CODE = "llm_model_not_offered"


async def resolve_llm_provider(
    ctx: NodeExecutionContext, provider_id: str, credential: str | None
) -> LLMProvider:
    """A configured provider using the project's secret (explicit or conventional) if any.

    Providers without API keys (local demo) are resolved without opening a DB session.
    """
    if credential is None and provider_id not in PROVIDER_SECRET_NAMES:
        return get_llm_provider(provider_id, ctx.settings)
    return await llm_provider_for_project(
        ctx.session_factory, ctx.settings, ctx.project_id, provider_id, credential
    )


async def validate_llm_provider(
    ctx: ValidationContext, provider_id: str, model: str | None, credential: str | None
) -> tuple[LLMProvider | None, list[ValidationIssue]]:
    """Mirror ``rag.llm`` validation: credential exists, provider configured, model offered."""
    try:
        resolved = await project_settings(
            ctx.session, ctx.settings, ctx.project_id, provider_id, credential
        )
    except AppError as exc:
        return None, [
            ValidationIssue(
                code=INVALID_CREDENTIAL_CODE, message=exc.message, field=CREDENTIAL_FIELD
            )
        ]
    try:
        provider = get_llm_provider(provider_id, resolved)
    except AppError as exc:
        return None, [
            ValidationIssue(
                code=PROVIDER_UNAVAILABLE_CODE, message=exc.message, field=PROVIDER_FIELD
            )
        ]
    if model is not None and model not in provider.models:
        return provider, [
            ValidationIssue(
                code=UNKNOWN_MODEL_CODE,
                message=f"Model '{model}' is not offered by provider '{provider.provider_id}'",
                severity=ValidationSeverity.WARNING,
                field=MODEL_FIELD,
            )
        ]
    return provider, []
