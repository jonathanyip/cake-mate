"""Budget API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    BudgetCategoryResponse,
    BudgetOverviewResponse,
    ContributionCreateRequest,
    ContributionResponse,
    ContributionUpdateRequest,
    ContributionsOverviewResponse,
    ExpenseCreateRequest,
    ExpenseResponse,
    ExpenseUpdateRequest,
    PaymentCreateRequest,
    PaymentResponse,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import User
from app.services import budget_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings/{wedding_id}", tags=["budget"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/budget", response_model=BudgetOverviewResponse)
async def get_budget_overview(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BudgetOverviewResponse:
    """Return budget totals and category rollups."""
    try:
        return await budget_service.get_budget_overview(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post(
    "/budget/default-categories",
    response_model=list[BudgetCategoryResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_default_categories(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BudgetCategoryResponse]:
    """Seed the standard starter budget categories for a wedding (idempotent)."""
    try:
        await budget_service.check_write_permission(db, wedding_id, current_user.id)
        return await budget_service.create_default_categories(db=db, wedding_id=wedding_id)
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/expenses", response_model=list[ExpenseResponse])
async def list_expenses(
    wedding_id: int,
    category_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ExpenseResponse]:
    """List wedding expenses, optionally filtered by category."""
    try:
        return await budget_service.get_expenses(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            category_id=category_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def add_expense(
    wedding_id: int,
    payload: ExpenseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    """Create a budget expense."""
    try:
        return await budget_service.add_expense(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/expenses/{expense_id}", response_model=ExpenseResponse)
async def update_expense(
    wedding_id: int,
    expense_id: int,
    payload: ExpenseUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    """Update an expense."""
    try:
        return await budget_service.update_expense(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            expense_id=expense_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post(
    "/expenses/{expense_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_payment(
    wedding_id: int,
    expense_id: int,
    payload: PaymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentResponse:
    """Record a payment against an expense."""
    try:
        return await budget_service.record_payment(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            expense_id=expense_id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/payment-schedule", response_model=list[ExpenseResponse])
async def get_payment_schedule(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ExpenseResponse]:
    """Return unpaid or partially paid expenses with due dates."""
    try:
        return await budget_service.get_payment_schedule(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/contributions", response_model=ContributionsOverviewResponse)
async def list_contributions(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContributionsOverviewResponse:
    """List wedding contributions and totals."""
    try:
        return await budget_service.get_contributions(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post(
    "/contributions",
    response_model=ContributionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_contribution(
    wedding_id: int,
    payload: ContributionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    """Create a contribution record."""
    try:
        return await budget_service.add_contribution(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/contributions/{contribution_id}", response_model=ContributionResponse)
async def update_contribution(
    wedding_id: int,
    contribution_id: int,
    payload: ContributionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    """Update an existing contribution."""
    try:
        return await budget_service.update_contribution(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            contribution_id=contribution_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)
