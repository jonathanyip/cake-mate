"""Task and checklist API route handlers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    ChecklistPhaseGroupResponse,
    ChecklistTemplateApplyRequest,
    ChecklistTemplateApplyResponse,
    TaskCreateRequest,
    TaskDeleteResponse,
    TaskResponse,
    TaskStatusUpdateRequest,
    TaskTimelineResponse,
    TaskUpdateRequest,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.models import TaskPhase, User
from app.services import task_service
from app.services.wedding_service import ServiceError

router = APIRouter(prefix="/weddings/{wedding_id}", tags=["tasks"])


def _raise_service_error(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/tasks", response_model=list[ChecklistPhaseGroupResponse])
async def get_checklist(
    wedding_id: int,
    phase: TaskPhase | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChecklistPhaseGroupResponse]:
    """Return the checklist grouped by phase."""
    try:
        return await task_service.get_checklist(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            phase=phase,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def add_task(
    wedding_id: int,
    payload: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    """Create a task."""
    try:
        return await task_service.add_task(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_none=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    wedding_id: int,
    task_id: int,
    payload: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    """Update task fields other than status."""
    try:
        return await task_service.update_task(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            task_id=task_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.patch("/tasks/{task_id}/status", response_model=TaskResponse)
async def update_task_status(
    wedding_id: int,
    task_id: int,
    payload: TaskStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    """Update a task status."""
    try:
        return await task_service.update_task_status(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            task_id=task_id,
            status=payload.status,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.delete("/tasks/{task_id}", response_model=TaskDeleteResponse)
async def remove_task(
    wedding_id: int,
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskDeleteResponse:
    """Soft delete a task."""
    try:
        return await task_service.remove_task(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            task_id=task_id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/tasks/upcoming", response_model=list[TaskResponse])
async def get_upcoming_tasks(
    wedding_id: int,
    days: int = Query(default=7, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TaskResponse]:
    """Return upcoming tasks due within the requested number of days."""
    try:
        return await task_service.get_upcoming_tasks(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            days=days,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/tasks/overdue", response_model=list[TaskResponse])
async def get_overdue_tasks(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TaskResponse]:
    """Return overdue tasks."""
    try:
        return await task_service.get_overdue_tasks(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.get("/tasks/timeline", response_model=list[TaskTimelineResponse])
async def get_timeline_status(
    wedding_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TaskTimelineResponse]:
    """Return checklist progress by phase."""
    try:
        return await task_service.get_timeline_status(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
        )
    except ServiceError as exc:
        _raise_service_error(exc)


@router.post(
    "/tasks/template",
    response_model=ChecklistTemplateApplyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_checklist_template(
    wedding_id: int,
    payload: ChecklistTemplateApplyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChecklistTemplateApplyResponse:
    """Apply the default checklist template to a wedding."""
    try:
        return await task_service.apply_checklist_template(
            db=db,
            wedding_id=wedding_id,
            user_id=current_user.id,
            wedding_date=payload.wedding_date,
        )
    except ServiceError as exc:
        _raise_service_error(exc)
