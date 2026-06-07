"""Authentication and authorization utilities."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models.models import User, WeddingMember, WeddingRole

security = HTTPBearer(auto_error=False)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

# Role hierarchy: owner > partner > planner > viewer
WRITE_ROLES = {WeddingRole.owner, WeddingRole.partner, WeddingRole.planner}
ADMIN_ROLES = {WeddingRole.owner, WeddingRole.partner}


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, get_settings().secret_key, algorithm=ALGORITHM)


async def get_or_create_user(
    db: AsyncSession,
    auth_provider: str,
    auth_id: str,
    email: str,
    name: str,
    avatar_url: Optional[str] = None,
) -> User:
    """Get existing user or create a new one (just-in-time provisioning)."""
    result = await db.execute(
        select(User).where(
            User.auth_provider == auth_provider,
            User.auth_id == auth_id,
        )
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            name=name,
            email=email,
            avatar_url=avatar_url,
            auth_provider=auth_provider,
            auth_id=auth_id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    return user


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Extract and validate the current user from the JWT token."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    return user


async def _get_membership(
    db: AsyncSession, wedding_id: int, user_id: int,
) -> WeddingMember:
    """Fetch and return the user's membership for a wedding, or raise 403."""
    result = await db.execute(
        select(WeddingMember).where(
            WeddingMember.wedding_id == wedding_id,
            WeddingMember.user_id == user_id,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this wedding",
        )
    return membership


async def require_member(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingMember:
    """Dependency that ensures the user is a member of the wedding (any role)."""
    return await _get_membership(db, wedding_id, current_user.id)


async def require_writer(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingMember:
    """Dependency that ensures the user can write (owner, partner, or planner)."""
    membership = await _get_membership(db, wedding_id, current_user.id)
    if membership.role not in WRITE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewers cannot modify wedding data",
        )
    return membership


async def require_admin(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingMember:
    """Dependency that ensures the user is an owner or partner."""
    membership = await _get_membership(db, wedding_id, current_user.id)
    if membership.role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners and partners can perform this action",
        )
    return membership
