"""Pick the best available LLM for AI features (pipelines, builder, copilot).

Explicit provider → that provider (with the given credential). Otherwise the server default,
upgraded to Gemini when the project/user has a Gemini key (personal key or project secret) or
the server has the built-in one; the keyless local demo provider is the last resort.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.llm.base import LLMProvider
from app.providers.llm.gemini import GEMINI_PROVIDER_ID
from app.providers.llm.local_extractive import LOCAL_EXTRACTIVE_PROVIDER_ID
from app.providers.llm.registry import get_llm_provider
from app.secrets.credentials import llm_provider_for_project, resolved_settings


async def auto_llm_provider(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    project_id: uuid.UUID,
    provider_id: str | None = None,
    credential: str | None = None,
) -> LLMProvider:
    """A configured provider; raises only when an explicitly requested one is unusable."""
    if provider_id:
        return await llm_provider_for_project(
            session_factory, settings, project_id, provider_id, credential
        )
    for candidate in dict.fromkeys([GEMINI_PROVIDER_ID, settings.default_llm_provider]):
        try:
            resolved = await resolved_settings(
                session_factory, settings, project_id, candidate, None
            )
            return get_llm_provider(candidate, resolved)
        except AppError:
            continue
    return get_llm_provider(LOCAL_EXTRACTIVE_PROVIDER_ID, settings)
