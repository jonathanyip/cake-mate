"""Guest API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    DietaryOptionListUpdateRequest,
    DietaryOptionResponse,
    GuestBulkCreateRequest,
    GuestDeleteResponse,
    GuestDietarySummaryResponse,
    GuestListQuery,
    GuestMealSummaryResponse,
    GuestRSVPSummaryResponse,
    GuestResponse,
    GuestCreateRequest,
    GuestUpdateRequest,
    MealOptionListUpdateRequest,
    MealOptionResponse,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import User
from app.services import guest_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings/{wedding_id}", tags=["guests"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/guests", response_model=list[GuestResponse])
async def list_guests(
    wedding_id: int,
    filters: GuestListQuery = Depends(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GuestResponse]:
    """List guests for a wedding with optional filters."""
    try:
        return await guest_service.get_guest_list(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            filters=filters.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/guests", response_model=GuestResponse, status_code=status.HTTP_201_CREATED)
async def add_guest(
    wedding_id: int,
    payload: GuestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GuestResponse:
    """Add one guest to a wedding."""
    try:
        return await guest_service.add_guest(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/guests/bulk", response_model=list[GuestResponse], status_code=status.HTTP_201_CREATED)
async def add_guests_bulk(
    wedding_id: int,
    payload: GuestBulkCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GuestResponse]:
    """Bulk create guests for a wedding."""
    try:
        return await guest_service.add_guests_bulk(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            guests=[guest.model_dump(exclude_none=True) for guest in payload.guests],
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/guests/summary/{summary_type}", response_model=GuestRSVPSummaryResponse | GuestMealSummaryResponse | GuestDietarySummaryResponse)
async def get_guest_summary(
    wedding_id: int,
    summary_type: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GuestRSVPSummaryResponse | GuestMealSummaryResponse | GuestDietarySummaryResponse:
    """Return guest summary metrics by summary type."""
    try:
        return await guest_service.get_guest_summary(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            summary_type=summary_type,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/guests/{guest_id}", response_model=GuestResponse)
async def get_guest(
    wedding_id: int,
    guest_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GuestResponse:
    """Return a single guest."""
    try:
        return await guest_service.get_guest(
            db=db,
            wedding_id=wedding_id,
            guest_id=guest_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/guests/{guest_id}", response_model=GuestResponse)
async def update_guest(
    wedding_id: int,
    guest_id: int,
    payload: GuestUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GuestResponse:
    """Update one guest."""
    try:
        return await guest_service.update_guest(
            db=db,
            wedding_id=wedding_id,
            guest_id=guest_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.delete("/guests/{guest_id}", response_model=GuestDeleteResponse)
async def remove_guest(
    wedding_id: int,
    guest_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GuestDeleteResponse:
    """Soft delete a guest."""
    try:
        return await guest_service.remove_guest(
            db=db,
            wedding_id=wedding_id,
            guest_id=guest_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/meal-options", response_model=list[MealOptionResponse])
async def get_meal_options(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MealOptionResponse]:
    """List meal options for a wedding."""
    try:
        return await guest_service.get_meal_options(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.put("/meal-options", response_model=list[MealOptionResponse])
async def set_meal_options(
    wedding_id: int,
    payload: MealOptionListUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MealOptionResponse]:
    """Create or update meal options for a wedding."""
    try:
        return await guest_service.set_meal_options(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            options=[option.model_dump(exclude_none=True) for option in payload.options],
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/dietary-options", response_model=list[DietaryOptionResponse])
async def get_dietary_options(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DietaryOptionResponse]:
    """List dietary options for a wedding."""
    try:
        return await guest_service.get_dietary_options(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.put("/dietary-options", response_model=list[DietaryOptionResponse])
async def set_dietary_options(
    wedding_id: int,
    payload: DietaryOptionListUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DietaryOptionResponse]:
    """Create or update dietary options for a wedding."""
    try:
        return await guest_service.set_dietary_options(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            options=[option.model_dump(exclude_none=True) for option in payload.options],
        )
    except ServiceError as exc:
        _raise_service_error(exc)
