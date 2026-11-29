"""Provider credential resolution: explicit secret name, conventional secret, server key."""

import uuid
from typing import Literal

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import KnowledgeBase, Project
from app.providers.embeddings.base import EmbeddingProvider
from app.providers.embeddings.registry import get_embedding_provider, get_embedding_provider_for_kb
from app.providers.llm.base import LLMProvider
from app.providers.llm.registry import get_llm_provider
from app.secrets.llm_keys import LlmCredentialError, default_org_key, get_org_key, key_value
from app.secrets.schemas import is_valid_secret_name
from app.secrets.service import SecretNotFoundError, find_secret_value, secret_exists

PROVIDER_SECRET_NAMES = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}
_SETTINGS_KEY_FIELDS = {
    "gemini": "gemini_api_key",
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
}
CredentialSource = Literal["personal_key", "project_secret", "server"]


def parse_credential(credential: str) -> uuid.UUID | str:
    """A personal-key UUID, or a project secret name; anything else is rejected."""
    try:
        return uuid.UUID(credential)
    except ValueError:
        pass
    if not is_valid_secret_name(credential):
        raise LlmCredentialError(
            "A credential must be a personal API key id or a project secret name",
            details={"field": "credential"},
        )
    return credential


def is_valid_credential_reference(value: object) -> bool:
    """True for ``None``/empty, a UUID string or a valid secret name (a reference, not a value)."""
    if value is None or value == "":
        return True
    if not isinstance(value, str):
        return False
    try:
        parse_credential(value)
    except LlmCredentialError:
        return False
    return True


async def _organization_id(session: AsyncSession, project_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(select(Project.organization_id).where(Project.id == project_id))


async def project_settings(
    session: AsyncSession,
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str,
    credential: str | None = None,
) -> Settings:
    """Settings copy whose key for ``provider_id`` is resolved for the project.

    ``credential``: a UUID selects that personal key (same organization, same provider);
    an UPPER_CASE name selects a project secret (must exist). Otherwise automatic: personal
    default key of the organization -> conventional project secret -> the server key already
    in ``settings``.
    """
    field = _SETTINGS_KEY_FIELDS.get(provider_id)
    if field is None:
        return settings
    value: str | None = None
    if credential:
        parsed = parse_credential(credential)
        if isinstance(parsed, uuid.UUID):
            org_id = await _organization_id(session, project_id)
            if org_id is None:
                raise LlmCredentialError("Project not found", details={"field": "credential"})
            key = await get_org_key(session, org_id, parsed, provider_id)
            value = await key_value(session, key)
        else:
            value = await find_secret_value(session, project_id, parsed)
            if value is None:
                raise SecretNotFoundError(f"Secret '{credential}' was not found in this project")
    else:
        org_id = await _organization_id(session, project_id)
        if org_id is not None:
            default = await default_org_key(session, org_id, provider_id)
            if default is not None:
                value = await key_value(session, default)
        if value is None:
            value = await find_secret_value(session, project_id, PROVIDER_SECRET_NAMES[provider_id])
    if value is None:
        return settings
    return settings.model_copy(update={field: SecretStr(value)})


async def resolved_settings(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str,
    credential: str | None,
) -> Settings:
    if provider_id not in _SETTINGS_KEY_FIELDS:
        return settings  # keyless providers need no database round trip
    async with session_factory() as session:
        resolved = await project_settings(session, settings, project_id, provider_id, credential)
        await session.commit()  # persists last_used_at
    return resolved


async def llm_provider_for_project(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str,
    credential: str | None = None,
) -> LLMProvider:
    """A configured LLM provider using the project's credentials where present."""
    resolved = await resolved_settings(
        session_factory, settings, project_id, provider_id, credential
    )
    return get_llm_provider(provider_id, resolved)


async def embedding_provider_for_project(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str,
    credential: str | None = None,
) -> EmbeddingProvider:
    """A configured embedding provider using the project's credentials where present."""
    resolved = await resolved_settings(
        session_factory, settings, project_id, provider_id, credential
    )
    return get_embedding_provider(provider_id, resolved)


async def kb_embedding_provider(
    session: AsyncSession, kb: KnowledgeBase, settings: Settings
) -> EmbeddingProvider:
    """The provider a KB was built with, using its project's key (convention name) if set."""
    resolved = await project_settings(session, settings, kb.project_id, kb.embedding_provider)
    return get_embedding_provider_for_kb(kb, resolved)


async def kb_embedding_provider_detached(
    session_factory: async_sessionmaker[AsyncSession], kb: KnowledgeBase, settings: Settings
) -> EmbeddingProvider:
    """Like :func:`kb_embedding_provider` but opens (and commits) its own short session."""
    async with session_factory() as session:
        provider = await kb_embedding_provider(session, kb, settings)
        await session.commit()
    return provider


async def credential_source(
    session: AsyncSession,
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str,
    credential: str | None = None,
) -> CredentialSource | None:
    """Where ``provider_id``'s key would come from (``None``: no key / nothing configured)."""
    field = _SETTINGS_KEY_FIELDS.get(provider_id)
    if field is None:
        return None
    if credential:
        parsed = parse_credential(credential)
        if isinstance(parsed, uuid.UUID):
            return "personal_key"
        return "project_secret" if await secret_exists(session, project_id, parsed) else None
    org_id = await _organization_id(session, project_id)
    if org_id is not None and await default_org_key(session, org_id, provider_id) is not None:
        return "personal_key"
    if await secret_exists(session, project_id, PROVIDER_SECRET_NAMES[provider_id]):
        return "project_secret"
    server_key: SecretStr | None = getattr(settings, field)
    if server_key is not None and server_key.get_secret_value():
        return "server"
    return None
