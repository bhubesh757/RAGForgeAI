"""Secret manager routes. Values are write-only: no endpoint ever returns them."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.db.models import ProjectSecret
from app.secrets import service
from app.secrets.crypto import display_preview
from app.secrets.schemas import SecretCreate, SecretList, SecretOut, SecretUpdate

router = APIRouter(prefix="/projects/{project_id}/secrets", tags=["secrets"])


def _out(secret: ProjectSecret) -> SecretOut:
    out = SecretOut.model_validate(secret)
    return out.model_copy(update={"preview": display_preview(secret.preview)})


@router.get("", response_model=SecretList)
async def list_secrets(project_id: uuid.UUID, session: DbSession, user: CurrentUser) -> SecretList:
    """List the project's secrets (metadata only)."""
    return SecretList(
        items=[_out(s) for s in await service.list_secrets(session, user, project_id)]
    )


@router.post("", response_model=SecretOut, status_code=status.HTTP_201_CREATED)
async def create_secret(
    project_id: uuid.UUID,
    body: SecretCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> SecretOut:
    """Create an encrypted secret; 409 when the name is taken."""
    secret = await service.create_secret(session, user, project_id, body, settings)
    await session.commit()
    return _out(secret)


@router.patch("/{secret_id}", response_model=SecretOut)
async def update_secret(
    project_id: uuid.UUID,
    secret_id: uuid.UUID,
    body: SecretUpdate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> SecretOut:
    """Rotate a secret's value and/or edit its description."""
    secret = await service.update_secret(session, user, project_id, secret_id, body, settings)
    await session.commit()
    return _out(secret)


@router.delete("/{secret_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_secret(
    project_id: uuid.UUID, secret_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a secret."""
    await service.delete_secret(session, user, project_id, secret_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
