"""Tests for authentication and RBAC enforcement."""

import pytest
import pytest_asyncio
from datetime import timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import create_access_token
from app.models.models import User, Wedding, WeddingMember, WeddingRole

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def viewer_user(db: AsyncSession):
    """Create a second user with viewer role."""
    user = User(
        name="Viewer User",
        email="viewer@example.com",
        auth_provider="test",
        auth_id="test-viewer-1",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture
async def viewer_member(db: AsyncSession, viewer_user: User, wedding: Wedding):
    """Give the viewer user viewer access to the wedding."""
    member = WeddingMember(
        user_id=viewer_user.id,
        wedding_id=wedding.id,
        role=WeddingRole.viewer,
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member


@pytest_asyncio.fixture
async def non_member_user(db: AsyncSession):
    """Create a user who is not a member of any wedding."""
    user = User(
        name="Outsider User",
        email="outsider@example.com",
        auth_provider="test",
        auth_id="test-outsider-1",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


# --- Authentication tests ---


async def test_unauthenticated_request_rejected(async_client_noauth):
    """Requests without a token should get 401."""
    response = await async_client_noauth.get("/api/weddings")
    assert response.status_code == 401


async def test_invalid_token_rejected(async_client_noauth):
    """Requests with an invalid token should get 401."""
    response = await async_client_noauth.get(
        "/api/weddings",
        headers={"Authorization": "******"},
    )
    assert response.status_code == 401


async def test_expired_token_rejected(async_client_noauth):
    """Requests with an expired token should get 401."""
    token = create_access_token({"sub": "999"}, expires_delta=timedelta(seconds=-1))
    response = await async_client_noauth.get(
        "/api/weddings",
        headers={"Authorization": "Bearer " + token},
    )
    assert response.status_code == 401


async def test_valid_token_accepted(async_client_noauth, user):
    """Requests with a valid token should succeed."""
    token = create_access_token({"sub": str(user.id)})
    response = await async_client_noauth.get(
        "/api/weddings",
        headers={"Authorization": "Bearer " + token},
    )
    assert response.status_code == 200


# --- RBAC tests ---


async def test_owner_can_update_wedding(db, user, wedding):
    """The owner should be able to update the wedding via the service layer."""
    from app.services import wedding_service

    result = await wedding_service.update_wedding(
        db, wedding.id, user.id, couple_name_1="Updated"
    )
    assert result["couple_name_1"] == "Updated"


async def test_viewer_cannot_write(db, viewer_user, viewer_member, wedding):
    """A viewer should not be able to update the wedding."""
    from app.services import wedding_service
    from app.services.wedding_service import ServiceError

    with pytest.raises(ServiceError) as exc_info:
        await wedding_service.update_wedding(
            db, wedding.id, viewer_user.id, couple_name_1="Hacked"
        )
    assert exc_info.value.status_code == 403


async def test_non_member_cannot_access(db, non_member_user, wedding):
    """A non-member should not be able to access the wedding."""
    from app.services import wedding_service
    from app.services.wedding_service import ServiceError

    with pytest.raises(ServiceError) as exc_info:
        await wedding_service.get_wedding(db, wedding.id, non_member_user.id)
    assert exc_info.value.status_code == 403


async def test_viewer_can_read(db, viewer_user, viewer_member, wedding):
    """A viewer should be able to read the wedding."""
    from app.services import wedding_service

    result = await wedding_service.get_wedding(db, wedding.id, viewer_user.id)
    assert result["id"] == wedding.id


async def test_membership_check(db, user, wedding):
    """check_membership should return role information for a valid member."""
    from app.services import wedding_service

    result = await wedding_service.check_membership(db, wedding.id, user.id)
    assert result["role"] == "owner"


async def test_write_permission_check(db, user, wedding):
    """check_write_permission should succeed for owners."""
    from app.services import wedding_service

    result = await wedding_service.check_write_permission(db, wedding.id, user.id)
    assert result["can_write"] is True


async def test_write_permission_denied_for_viewer(
    db, viewer_user, viewer_member, wedding
):
    """check_write_permission should fail for viewers."""
    from app.services import wedding_service
    from app.services.wedding_service import ServiceError

    with pytest.raises(ServiceError) as exc_info:
        await wedding_service.check_write_permission(
            db, wedding.id, viewer_user.id
        )
    assert exc_info.value.status_code == 403


# --- Dev login tests ---


async def test_dev_login_returns_token(async_client_noauth):
    """Dev login should return a valid JWT when debug mode is on."""
    response = await async_client_noauth.post("/api/auth/dev-login")
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
