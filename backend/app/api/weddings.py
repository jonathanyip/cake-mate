"""Wedding API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    PlanningOverviewResponse,
    WeddingContextResponse,
    WeddingCreateRequest,
    WeddingResponse,
    WeddingUpdateRequest,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import User
from app.services import wedding_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings", tags=["weddings"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("", response_model=WeddingResponse, status_code=status.HTTP_201_CREATED)
async def create_wedding(
    payload: WeddingCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingResponse:
    """Create a wedding for the authenticated user."""
    try:
        return await wedding_service.create_wedding(
            db=db,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("", response_model=list[WeddingResponse])
async def list_weddings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WeddingResponse]:
    """List weddings available to the authenticated user."""
    try:
        return await wedding_service.list_weddings(db=db, user_id=current_user.id)
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/{wedding_id}", response_model=WeddingResponse)
async def get_wedding(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingResponse:
    """Return one wedding by id."""
    try:
        return await wedding_service.get_wedding(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/{wedding_id}", response_model=WeddingResponse)
async def update_wedding(
    wedding_id: int,
    payload: WeddingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingResponse:
    """Update wedding details."""
    try:
        return await wedding_service.update_wedding(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/{wedding_id}/context", response_model=WeddingContextResponse)
async def get_wedding_context(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WeddingContextResponse:
    """Return wedding planning context and summary metrics."""
    try:
        return await wedding_service.get_wedding_context(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/{wedding_id}/overview", response_model=PlanningOverviewResponse)
async def get_planning_overview(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningOverviewResponse:
    """Return a high-level planning overview for a wedding."""
    try:
        return await wedding_service.get_planning_overview(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)
