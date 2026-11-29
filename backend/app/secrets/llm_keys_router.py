"""``/me/llm-keys`` routes: a user's own provider keys (owner-only, write-only values)."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.secrets import llm_keys as service
from app.secrets.llm_keys import LlmKeyCreate, LlmKeyList, LlmKeyOut, LlmKeyUpdate

router = APIRouter(prefix="/me/llm-keys", tags=["llm-keys"])


@router.get("", response_model=LlmKeyList)
async def list_llm_keys(session: DbSession, user: CurrentUser) -> LlmKeyList:
    """List the caller's keys."""
    return LlmKeyList(items=[service.to_out(k) for k in await service.list_keys(session, user)])


@router.post("", response_model=LlmKeyOut, status_code=status.HTTP_201_CREATED)
async def create_llm_key(
    body: LlmKeyCreate, session: DbSession, user: CurrentUser, settings: AppSettings
) -> LlmKeyOut:
    """Add a key."""
    key = await service.create_key(session, user, body, settings)
    await session.commit()
    return service.to_out(key)


@router.patch("/{key_id}", response_model=LlmKeyOut)
async def update_llm_key(
    key_id: uuid.UUID,
    body: LlmKeyUpdate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> LlmKeyOut:
    """Rename, rotate or set as default."""
    key = await service.update_key(session, user, key_id, body, settings)
    await session.commit()
    return service.to_out(key)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_llm_key(key_id: uuid.UUID, session: DbSession, user: CurrentUser) -> Response:
    """Delete a key."""
    await service.delete_key(session, user, key_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
