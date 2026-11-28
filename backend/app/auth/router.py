"""Authentication HTTP routes."""

from fastapi import APIRouter, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.auth.security import create_access_token
from app.auth.service import authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, session: DbSession, settings: AppSettings
) -> TokenResponse:
    """Register a user (with a personal organization) and return an access token."""
    user = await register_user(session, body, settings)
    await session.commit()
    return TokenResponse(
        access_token=create_access_token(user.id, settings), user=UserOut.model_validate(user)
    )


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, session: DbSession, settings: AppSettings) -> TokenResponse:
    """Exchange email + password for an access token."""
    user = await authenticate_user(session, body, settings)
    return TokenResponse(
        access_token=create_access_token(user.id, settings), user=UserOut.model_validate(user)
    )


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    """Return the authenticated user."""
    return UserOut.model_validate(user)
