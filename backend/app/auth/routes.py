"""OAuth authentication routes (Google OAuth)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.database import get_db
from app.auth.dependencies import create_access_token, get_or_create_user

router = APIRouter(prefix="/auth", tags=["auth"])


class GoogleAuthRequest(BaseModel):
    """Request body for Google OAuth token exchange."""
    auth_id: str
    email: str
    name: str
    avatar_url: str | None = None


class TokenResponse(BaseModel):
    """Response with JWT access token."""
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """User information response."""
    id: int
    name: str
    email: str
    avatar_url: str | None = None


@router.post("/google", response_model=TokenResponse)
async def google_auth(
    request: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate with Google OAuth.

    In production, this endpoint would validate the Google OAuth token.
    For now, it accepts the Google user info and creates/returns a JWT.
    """
    user = await get_or_create_user(
        db=db,
        auth_provider="google",
        auth_id=request.auth_id,
        email=request.email,
        name=request.name,
        avatar_url=request.avatar_url,
    )

    access_token = create_access_token(data={"sub": str(user.id)})
    return TokenResponse(access_token=access_token)


@router.post("/dev-login", response_model=TokenResponse)
async def dev_login(
    db: AsyncSession = Depends(get_db),
):
    """
    Development-only login endpoint.
    Creates a test user and returns a JWT token.
    """
    user = await get_or_create_user(
        db=db,
        auth_provider="dev",
        auth_id="dev-user-1",
        email="dev@cakemate.test",
        name="Dev User",
    )

    access_token = create_access_token(data={"sub": str(user.id)})
    return TokenResponse(access_token=access_token)
