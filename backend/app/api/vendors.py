"""Vendor API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    BookVendorResponse,
    VendorCompareResponse,
    VendorCreateRequest,
    VendorPipelineResponse,
    VendorResponse,
    VendorUpdateRequest,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import User
from app.services import vendor_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings/{wedding_id}", tags=["vendors"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/vendors", response_model=VendorPipelineResponse)
async def get_vendor_pipeline(
    wedding_id: int,
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorPipelineResponse:
    """Return the vendor pipeline grouped by status."""
    try:
        return await vendor_service.get_vendor_pipeline(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            category=category,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/vendors", response_model=VendorResponse, status_code=status.HTTP_201_CREATED)
async def add_vendor(
    wedding_id: int,
    payload: VendorCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorResponse:
    """Add a vendor to the wedding pipeline."""
    try:
        return await vendor_service.add_vendor(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/vendors/compare/{category}", response_model=VendorCompareResponse)
async def compare_vendors(
    wedding_id: int,
    category: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorCompareResponse:
    """Compare vendors in a category."""
    try:
        return await vendor_service.compare_vendors(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            category=category,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/vendors/{vendor_id}", response_model=VendorResponse)
async def get_vendor(
    wedding_id: int,
    vendor_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorResponse:
    """Return one vendor."""
    try:
        return await vendor_service.get_vendor(
            db=db,
            wedding_id=wedding_id,
            vendor_id=vendor_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/vendors/{vendor_id}", response_model=VendorResponse)
async def update_vendor(
    wedding_id: int,
    vendor_id: int,
    payload: VendorUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorResponse:
    """Update vendor details."""
    try:
        return await vendor_service.update_vendor(
            db=db,
            wedding_id=wedding_id,
            vendor_id=vendor_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/vendors/{vendor_id}/book", response_model=BookVendorResponse)
async def book_vendor(
    wedding_id: int,
    vendor_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BookVendorResponse:
    """Book a vendor and create a linked budget expense when needed."""
    try:
        return await vendor_service.book_vendor(
            db=db,
            wedding_id=wedding_id,
            vendor_id=vendor_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.delete("/vendors/{vendor_id}", response_model=VendorResponse)
async def remove_vendor(
    wedding_id: int,
    vendor_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VendorResponse:
    """Soft delete a vendor."""
    try:
        return await vendor_service.remove_vendor(
            db=db,
            wedding_id=wedding_id,
            vendor_id=vendor_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)
