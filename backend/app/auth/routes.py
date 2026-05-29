"""OAuth authentication routes (Google OAuth)."""

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import create_access_token, get_or_create_user
from app.config import get_settings
from app.database import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class GoogleAuthRequest(BaseModel):
    """Request body for Google OAuth token exchange."""

    id_token: str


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


async def verify_google_token(id_token: str) -> dict[str, str | None]:
    """Validate a Google ID token and return the user info from Google."""

    settings = get_settings()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": id_token},
            )
        response.raise_for_status()
        token_info = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid Google token") from None

    if token_info.get("aud") != settings.google_client_id:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    auth_id = token_info.get("sub")
    email = token_info.get("email")
    name = token_info.get("name")

    if not auth_id or not email or not name:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    return {
        "sub": auth_id,
        "email": email,
        "name": name,
        "picture": token_info.get("picture"),
    }


@router.post("/google", response_model=TokenResponse)
async def google_auth(
    request: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate with Google OAuth."""

    google_user = await verify_google_token(request.id_token)

    user = await get_or_create_user(
        db=db,
        auth_provider="google",
        auth_id=google_user["sub"],
        email=google_user["email"],
        name=google_user["name"],
        avatar_url=google_user["picture"],
    )

    access_token = create_access_token(data={"sub": str(user.id)})
    return TokenResponse(access_token=access_token)


@router.post("/dev-login", response_model=TokenResponse)
async def dev_login(
    db: AsyncSession = Depends(get_db),
):
    """Development-only login endpoint."""

    if not get_settings().debug:
        raise HTTPException(status_code=403, detail="Dev login is disabled")

    user = await get_or_create_user(
        db=db,
        auth_provider="dev",
        auth_id="dev-user-1",
        email="dev@cakemate.test",
        name="Dev User",
    )

    access_token = create_access_token(data={"sub": str(user.id)})
    return TokenResponse(access_token=access_token)
