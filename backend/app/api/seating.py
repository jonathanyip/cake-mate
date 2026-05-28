"""Seating API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    AddTableResponse,
    AssignSeatRequest,
    AssignSeatResponse,
    RemoveSeatResponse,
    RemoveTableResponse,
    SeatingChartResponse,
    SeatingSuggestionRequest,
    SeatingSuggestionResponse,
    TableCreateRequest,
    TableDetailsResponse,
    TableUpdateRequest,
    UnseatedGuestsResponse,
    UpdateTableResponse,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import User
from app.services import seating_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings/{wedding_id}", tags=["seating"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/seating", response_model=SeatingChartResponse)
async def get_seating_chart(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SeatingChartResponse:
    """Return the current seating chart."""
    try:
        return await seating_service.get_seating_chart(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/seating/tables", response_model=AddTableResponse, status_code=status.HTTP_201_CREATED)
async def add_table(
    wedding_id: int,
    payload: TableCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AddTableResponse:
    """Create a seating table."""
    try:
        return await seating_service.add_table(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/seating/tables/{table_id}", response_model=TableDetailsResponse)
async def get_table_details(
    wedding_id: int,
    table_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TableDetailsResponse:
    """Return one table with guest details."""
    try:
        return await seating_service.get_table_details(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            table_id=table_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/seating/tables/{table_id}", response_model=UpdateTableResponse)
async def update_table(
    wedding_id: int,
    table_id: int,
    payload: TableUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UpdateTableResponse:
    """Update a seating table."""
    try:
        return await seating_service.update_table(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            table_id=table_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.delete("/seating/tables/{table_id}", response_model=RemoveTableResponse)
async def remove_table(
    wedding_id: int,
    table_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RemoveTableResponse:
    """Delete a seating table."""
    try:
        return await seating_service.remove_table(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            table_id=table_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/seating/assign", response_model=AssignSeatResponse, status_code=status.HTTP_201_CREATED)
async def assign_seat(
    wedding_id: int,
    payload: AssignSeatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignSeatResponse:
    """Assign an attending guest to a table."""
    try:
        return await seating_service.assign_seat(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            guest_id=payload.guest_id,
            table_id=payload.table_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.delete("/seating/assign/{guest_id}", response_model=RemoveSeatResponse)
async def remove_seat(
    wedding_id: int,
    guest_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RemoveSeatResponse:
    """Remove a guest's seat assignment."""
    try:
        return await seating_service.remove_seat(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            guest_id=guest_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/seating/unseated", response_model=UnseatedGuestsResponse)
async def get_unseated_guests(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnseatedGuestsResponse:
    """Return attending guests without seats."""
    try:
        return await seating_service.get_unseated_guests(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/seating/suggest", response_model=SeatingSuggestionResponse)
async def suggest_seating(
    wedding_id: int,
    payload: SeatingSuggestionRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SeatingSuggestionResponse:
    """Return suggested seat assignments for unseated guests."""
    try:
        return await seating_service.suggest_seating(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            strategy=payload.strategy if payload else "by_side",
        )
    except ServiceError as exc:
        _raise_service_error(exc)
