"""API key management routes (JWT user auth, project-scoped)."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.api_keys import service
from app.api_keys.schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyList, ApiKeyOut, ApiKeyUpdate
from app.auth.dependencies import CurrentUser

router = APIRouter(prefix="/projects/{project_id}/api-keys", tags=["api-keys"])


@router.get("", response_model=ApiKeyList)
async def list_api_keys(project_id: uuid.UUID, session: DbSession, user: CurrentUser) -> ApiKeyList:
    """List a project's API keys (tokens are never returned)."""
    keys = await service.list_api_keys(session, user, project_id)
    return ApiKeyList(items=[ApiKeyOut.model_validate(key) for key in keys])


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    project_id: uuid.UUID,
    body: ApiKeyCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> ApiKeyCreated:
    """Create a key. The full token is in this response only."""
    api_key, token = await service.create_api_key(session, user, project_id, body, settings)
    await session.commit()
    return ApiKeyCreated(api_key=ApiKeyOut.model_validate(api_key), token=token)


@router.patch("/{key_id}", response_model=ApiKeyOut)
async def update_api_key(
    project_id: uuid.UUID,
    key_id: uuid.UUID,
    body: ApiKeyUpdate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> ApiKeyOut:
    """Set or clear the key's per-minute rate limit."""
    api_key = await service.update_api_key(session, user, project_id, key_id, body, settings)
    await session.commit()
    return ApiKeyOut.model_validate(api_key)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    project_id: uuid.UUID, key_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Revoke a key; it stops working immediately."""
    await service.revoke_api_key(session, user, project_id, key_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
