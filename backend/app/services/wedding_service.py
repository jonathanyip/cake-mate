"""Wedding domain service business logic."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    BudgetCategory,
    Contribution,
    Expense,
    Guest,
    InvitationStatus,
    PipelineStatus,
    RSVPStatus,
    SeatAssignment,
    SeatingTable,
    Task,
    TaskPhase,
    TaskStatus,
    User,
    Vendor,
    Wedding,
    WeddingActivity,
    WeddingMember,
    WeddingModule,
    WeddingRole,
    WeddingStatus,
)

logger = logging.getLogger(__name__)

WRITE_ROLES = {WeddingRole.owner, WeddingRole.partner, WeddingRole.planner}
ALLOWED_WEDDING_FIELDS = {
    "couple_name_1",
    "couple_name_2",
    "couple_side_1",
    "couple_side_2",
    "date",
    "location",
    "currency",
    "timezone",
    "total_budget",
    "theme",
    "status",
}
PHASE_DAY_OFFSETS = {
    TaskPhase.month_12: 365,
    TaskPhase.month_10_11: 320,
    TaskPhase.month_8_9: 260,
    TaskPhase.month_6_7: 200,
    TaskPhase.month_4_5: 140,
    TaskPhase.month_2_3: 75,
    TaskPhase.month_1: 30,
    TaskPhase.wedding_day: 0,
}


class ServiceError(Exception):
    """Base exception for service-layer failures."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationError(ServiceError):
    """Raised when service input is invalid."""


class NotFoundError(ServiceError):
    """Raised when a requested resource does not exist."""


class AuthorizationError(ServiceError):
    """Raised when a user is not allowed to access a resource."""


async def create_wedding(
    db: AsyncSession,
    user_id: int,
    couple_name_1: str,
    couple_name_2: str,
    date: date | str | None = None,
    total_budget: Decimal | float | int | str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Create a wedding and add the requesting user as owner."""
    user = await _get_user(db, user_id)
    wedding = Wedding(
        couple_name_1=_require_text(couple_name_1, "couple_name_1"),
        couple_name_2=_require_text(couple_name_2, "couple_name_2"),
        date=_coerce_date(date),
        total_budget=_coerce_decimal(total_budget, "total_budget"),
        **_normalize_wedding_fields(fields),
    )
    db.add(wedding)
    await db.flush()

    db.add(
        WeddingMember(
            user_id=user.id,
            wedding_id=wedding.id,
            role=WeddingRole.owner,
        )
    )
    await db.flush()
    await _log_activity(
        db,
        wedding_id=wedding.id,
        user_id=user_id,
        action="created",
        entity_type="wedding",
        entity_id=wedding.id,
        changes={
            "couple_name_1": wedding.couple_name_1,
            "couple_name_2": wedding.couple_name_2,
            "date": _serialize_date(wedding.date),
            "total_budget": _serialize_decimal(wedding.total_budget),
        },
    )
    await db.commit()
    logger.info("Created wedding %s for user %s", wedding.id, user_id)
    return await get_wedding(db, wedding.id, user_id)


async def get_wedding(db: AsyncSession, wedding_id: int, user_id: int) -> dict[str, Any]:
    """Get wedding details for an authorized member."""
    membership = await _require_membership(db, wedding_id, user_id)
    wedding = await _get_wedding_record(db, wedding_id)
    module_result = await db.execute(
        select(WeddingModule)
        .where(WeddingModule.wedding_id == wedding_id)
        .order_by(WeddingModule.display_order.asc(), WeddingModule.id.asc())
    )
    return {
        **_serialize_wedding(wedding),
        "member_role": membership.role.value,
        "member_count": await _count_wedding_members(db, wedding_id),
        "modules": [_serialize_module(module) for module in module_result.scalars().all()],
    }


async def list_weddings(db: AsyncSession, user_id: int) -> list[dict[str, Any]]:
    """List all weddings the user belongs to."""
    await _get_user(db, user_id)
    result = await db.execute(
        select(Wedding, WeddingMember.role)
        .join(WeddingMember, WeddingMember.wedding_id == Wedding.id)
        .where(WeddingMember.user_id == user_id)
        .order_by(Wedding.updated_at.desc(), Wedding.id.desc())
    )
    weddings: list[dict[str, Any]] = []
    for wedding, role in result.all():
        weddings.append(
            {
                **_serialize_wedding(wedding),
                "member_role": role.value,
                "member_count": await _count_wedding_members(db, wedding.id),
            }
        )
    return weddings


async def update_wedding(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    **fields: Any,
) -> dict[str, Any]:
    """Update wedding settings and recalculate task due dates when needed."""
    membership = await _require_write_membership(db, wedding_id, user_id)
    wedding = await _get_wedding_record(db, wedding_id)
    if not fields:
        return await get_wedding(db, wedding_id, user_id)

    normalized = _normalize_wedding_update(fields)
    changes: dict[str, Any] = {}
    task_dates_updated = 0

    for field_name, new_value in normalized.items():
        old_value = getattr(wedding, field_name)
        if old_value == new_value:
            continue
        setattr(wedding, field_name, new_value)
        changes[field_name] = {
            "old": _serialize_scalar(old_value),
            "new": _serialize_scalar(new_value),
        }

    if not changes:
        return await get_wedding(db, wedding_id, user_id)

    if "date" in changes:
        task_dates_updated = await _recalculate_task_due_dates(db, wedding_id, wedding.date)
        changes["task_due_dates_recalculated"] = {"count": task_dates_updated}

    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="updated",
        entity_type="wedding",
        entity_id=wedding_id,
        changes=changes,
    )
    await db.commit()
    logger.info(
        "Updated wedding %s by user %s with role %s", wedding_id, user_id, membership.role.value
    )
    payload = await get_wedding(db, wedding_id, user_id)
    payload["task_due_dates_recalculated"] = task_dates_updated
    return payload


async def get_wedding_context(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    """Return a snapshot of wedding context and key planning metrics."""
    membership = await _require_membership(db, wedding_id, user_id)
    wedding = await _get_wedding_record(db, wedding_id)
    task_summary = await _get_task_summary(db, wedding_id)
    guest_summary = await _get_guest_summary(db, wedding_id)
    budget_summary = await _get_budget_summary(db, wedding)
    vendor_summary = await _get_vendor_summary(db, wedding_id)

    return {
        "wedding": {
            **_serialize_wedding(wedding),
            "member_role": membership.role.value,
            "days_until_wedding": _days_until(wedding.date),
            "planning_phase": _planning_phase(wedding.date),
        },
        "progress": {
            "tasks_completed": task_summary["completed"],
            "tasks_total": task_summary["total"],
            "completion_percentage": task_summary["completion_percentage"],
            "overdue_tasks": task_summary["overdue"],
        },
        "key_stats": {
            "guests": guest_summary,
            "budget": budget_summary,
            "vendors": vendor_summary,
            "tasks": task_summary,
        },
    }


async def get_planning_overview(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    """Return high-level progress across all planning modules."""
    await _require_membership(db, wedding_id, user_id)
    wedding = await _get_wedding_record(db, wedding_id)
    task_summary = await _get_task_summary(db, wedding_id)
    guest_summary = await _get_guest_summary(db, wedding_id)
    budget_summary = await _get_budget_summary(db, wedding)
    vendor_summary = await _get_vendor_summary(db, wedding_id)
    seating_summary = await _get_seating_summary(db, wedding_id)
    module_result = await db.execute(
        select(WeddingModule)
        .where(WeddingModule.wedding_id == wedding_id)
        .order_by(WeddingModule.display_order.asc(), WeddingModule.id.asc())
    )

    return {
        "wedding_id": wedding.id,
        "couple": f"{wedding.couple_name_1} & {wedding.couple_name_2}",
        "date": _serialize_date(wedding.date),
        "status": wedding.status.value,
        "days_until_wedding": _days_until(wedding.date),
        "planning_phase": _planning_phase(wedding.date),
        "modules": {
            "tasks": task_summary,
            "guests": guest_summary,
            "budget": budget_summary,
            "vendors": vendor_summary,
            "seating": seating_summary,
            "enabled": [_serialize_module(module) for module in module_result.scalars().all()],
        },
    }


async def check_membership(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    """Verify the user belongs to the wedding and return their role."""
    membership = await _require_membership(db, wedding_id, user_id)
    return {
        "wedding_id": wedding_id,
        "user_id": user_id,
        "role": membership.role.value,
    }


async def check_write_permission(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    """Verify the user can write to the wedding."""
    membership = await _require_write_membership(db, wedding_id, user_id)
    return {
        "wedding_id": wedding_id,
        "user_id": user_id,
        "role": membership.role.value,
        "can_write": True,
    }


async def _get_user(db: AsyncSession, user_id: int) -> User:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise NotFoundError(f"User {user_id} was not found", 404)
    return user


async def _get_wedding_record(db: AsyncSession, wedding_id: int) -> Wedding:
    result = await db.execute(select(Wedding).where(Wedding.id == wedding_id))
    wedding = result.scalar_one_or_none()
    if wedding is None:
        raise NotFoundError(f"Wedding {wedding_id} was not found", 404)
    return wedding


async def _require_membership(
    db: AsyncSession, wedding_id: int, user_id: int
) -> WeddingMember:
    result = await db.execute(
        select(WeddingMember).where(
            WeddingMember.wedding_id == wedding_id,
            WeddingMember.user_id == user_id,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is not None:
        return membership
    await _get_wedding_record(db, wedding_id)
    raise AuthorizationError(
        f"User {user_id} is not a member of wedding {wedding_id}", 403
    )


async def _require_write_membership(
    db: AsyncSession, wedding_id: int, user_id: int
) -> WeddingMember:
    membership = await _require_membership(db, wedding_id, user_id)
    if membership.role not in WRITE_ROLES:
        raise AuthorizationError(
            f"User {user_id} does not have write access to wedding {wedding_id}", 403
        )
    return membership


async def _count_wedding_members(db: AsyncSession, wedding_id: int) -> int:
    result = await db.execute(
        select(func.count(WeddingMember.id)).where(WeddingMember.wedding_id == wedding_id)
    )
    return int(result.scalar_one() or 0)


async def _recalculate_task_due_dates(
    db: AsyncSession, wedding_id: int, wedding_date: date | None
) -> int:
    result = await db.execute(
        select(Task).where(Task.wedding_id == wedding_id, Task.deleted_at.is_(None))
    )
    tasks = result.scalars().all()
    for task in tasks:
        task.due_date = _due_date_for_phase(wedding_date, task.phase)
    return len(tasks)


async def log_activity(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> WeddingActivity:
    return await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        changes=changes,
        correlation_id=correlation_id,
    )


async def _log_activity(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> WeddingActivity:
    activity = WeddingActivity(
        wedding_id=wedding_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        changes=_json_safe(changes) if changes is not None else None,
        correlation_id=correlation_id,
    )
    db.add(activity)
    await db.flush()
    logger.info(
        "Logged wedding activity action=%s entity=%s:%s wedding=%s user=%s",
        action,
        entity_type,
        entity_id,
        wedding_id,
        user_id,
    )
    return activity


async def log_activity(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> WeddingActivity:
    return await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        changes=changes,
        correlation_id=correlation_id,
    )


async def _get_task_summary(db: AsyncSession, wedding_id: int) -> dict[str, Any]:
    today = date.today()
    result = await db.execute(
        select(
            func.count(Task.id),
            func.coalesce(
                func.sum(case((Task.status == TaskStatus.done, 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Task.status != TaskStatus.done)
                            & (Task.status != TaskStatus.skipped)
                            & Task.due_date.is_not(None)
                            & (Task.due_date < today),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(Task.wedding_id == wedding_id, Task.deleted_at.is_(None))
    )
    total, completed, overdue = result.one()
    total = int(total or 0)
    completed = int(completed or 0)
    overdue = int(overdue or 0)
    return {
        "total": total,
        "completed": completed,
        "pending": max(total - completed, 0),
        "overdue": overdue,
        "completion_percentage": round((completed / total) * 100, 2) if total else 0.0,
    }


async def _get_guest_summary(db: AsyncSession, wedding_id: int) -> dict[str, Any]:
    result = await db.execute(
        select(
            func.count(Guest.id),
            func.coalesce(func.sum(Guest.head_count), 0),
            func.coalesce(
                func.sum(
                    case((Guest.rsvp_status == RSVPStatus.attending, Guest.head_count), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((Guest.rsvp_status == RSVPStatus.pending, Guest.head_count), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (Guest.invitation_status != InvitationStatus.not_sent, Guest.head_count),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
    )
    households, headcount, attending, pending_rsvp, invited = result.one()
    return {
        "households": int(households or 0),
        "headcount": int(headcount or 0),
        "attending": int(attending or 0),
        "pending_rsvp": int(pending_rsvp or 0),
        "invited": int(invited or 0),
    }


async def _get_budget_summary(db: AsyncSession, wedding: Wedding) -> dict[str, Any]:
    wedding_id = wedding.id
    category_result = await db.execute(
        select(func.coalesce(func.sum(BudgetCategory.planned_amount), 0)).where(
            BudgetCategory.wedding_id == wedding_id
        )
    )
    expense_result = await db.execute(
        select(
            func.coalesce(func.sum(Expense.estimated_cost), 0),
            func.coalesce(func.sum(Expense.actual_cost), 0),
        ).where(Expense.wedding_id == wedding_id)
    )
    contribution_result = await db.execute(
        select(
            func.coalesce(func.sum(Contribution.pledged_amount), 0),
            func.coalesce(func.sum(Contribution.received_amount), 0),
        ).where(Contribution.wedding_id == wedding_id)
    )
    planned = category_result.scalar_one()
    estimated, actual = expense_result.one()
    pledged, received = contribution_result.one()
    total_budget = wedding.total_budget or Decimal("0")
    actual_spend = actual or Decimal("0")
    return {
        "total_budget": _serialize_decimal(wedding.total_budget),
        "planned": _serialize_decimal(planned),
        "estimated": _serialize_decimal(estimated),
        "actual": _serialize_decimal(actual),
        "pledged_contributions": _serialize_decimal(pledged),
        "received_contributions": _serialize_decimal(received),
        "remaining_budget": _serialize_decimal(total_budget - actual_spend),
    }


async def _get_vendor_summary(db: AsyncSession, wedding_id: int) -> dict[str, Any]:
    result = await db.execute(
        select(
            func.count(Vendor.id),
            func.coalesce(
                func.sum(case((Vendor.pipeline_status == PipelineStatus.booked, 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Vendor.pipeline_status == PipelineStatus.quoted, 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Vendor.pipeline_status == PipelineStatus.contacted, 1), else_=0)),
                0,
            ),
        ).where(Vendor.wedding_id == wedding_id, Vendor.deleted_at.is_(None))
    )
    total, booked, quoted, contacted = result.one()
    return {
        "total": int(total or 0),
        "booked": int(booked or 0),
        "quoted": int(quoted or 0),
        "contacted": int(contacted or 0),
    }


async def _get_seating_summary(db: AsyncSession, wedding_id: int) -> dict[str, Any]:
    tables_result = await db.execute(
        select(func.count(SeatingTable.id)).where(SeatingTable.wedding_id == wedding_id)
    )
    seated_result = await db.execute(
        select(func.count(SeatAssignment.id))
        .select_from(SeatAssignment)
        .join(SeatingTable, SeatingTable.id == SeatAssignment.table_id)
        .where(SeatingTable.wedding_id == wedding_id)
    )
    guests_result = await db.execute(
        select(func.count(Guest.id)).where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
    )
    tables = int(tables_result.scalar_one() or 0)
    seated = int(seated_result.scalar_one() or 0)
    guests = int(guests_result.scalar_one() or 0)
    return {
        "tables": tables,
        "seated_guests": seated,
        "unseated_guests": max(guests - seated, 0),
    }


def _normalize_wedding_fields(fields: dict[str, Any]) -> dict[str, Any]:
    unknown_fields = set(fields) - (ALLOWED_WEDDING_FIELDS - {"couple_name_1", "couple_name_2", "date", "total_budget"})
    if unknown_fields:
        raise ValidationError(f"Unsupported wedding fields: {', '.join(sorted(unknown_fields))}")
    normalized: dict[str, Any] = {}
    for key, value in fields.items():
        if key in {"couple_side_1", "couple_side_2", "location", "currency", "timezone", "theme"}:
            normalized[key] = _coerce_optional_text(value, key)
        elif key == "status":
            normalized[key] = _coerce_enum(value, WeddingStatus, key)
    return normalized


def _normalize_wedding_update(fields: dict[str, Any]) -> dict[str, Any]:
    unknown_fields = set(fields) - ALLOWED_WEDDING_FIELDS
    if unknown_fields:
        raise ValidationError(f"Unsupported wedding fields: {', '.join(sorted(unknown_fields))}")

    normalized = _normalize_wedding_fields(
        {
            key: value
            for key, value in fields.items()
            if key in {"couple_side_1", "couple_side_2", "location", "currency", "timezone", "theme", "status"}
        }
    )
    if "couple_name_1" in fields:
        normalized["couple_name_1"] = _require_text(fields["couple_name_1"], "couple_name_1")
    if "couple_name_2" in fields:
        normalized["couple_name_2"] = _require_text(fields["couple_name_2"], "couple_name_2")
    if "date" in fields:
        normalized["date"] = _coerce_date(fields["date"])
    if "total_budget" in fields:
        normalized["total_budget"] = _coerce_decimal(fields["total_budget"], "total_budget")
    return normalized


def _coerce_date(value: date | str | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValidationError(f"Invalid date for date: {value}") from exc


def _coerce_decimal(
    value: Decimal | float | int | str | None, field_name: str
) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid decimal for {field_name}: {value}") from exc
    if decimal_value < 0:
        raise ValidationError(f"{field_name} cannot be negative")
    return decimal_value.quantize(Decimal("0.01"))


def _coerce_enum(value: Any, enum_cls: Any, field_name: str) -> Any:
    if value is None:
        raise ValidationError(f"{field_name} cannot be null")
    if isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError as exc:
        allowed = ", ".join(item.value for item in enum_cls)
        raise ValidationError(f"Invalid {field_name}. Expected one of: {allowed}") from exc


def _require_text(value: Any, field_name: str) -> str:
    text = _coerce_optional_text(value, field_name)
    if text is None:
        raise ValidationError(f"{field_name} is required")
    return text


def _coerce_optional_text(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        raise ValidationError(f"{field_name} cannot be blank")
    return text


def _due_date_for_phase(wedding_date: date | None, phase: TaskPhase) -> date | None:
    if wedding_date is None:
        return None
    return wedding_date - timedelta(days=PHASE_DAY_OFFSETS[phase])


def _days_until(wedding_date: date | None) -> int | None:
    if wedding_date is None:
        return None
    return (wedding_date - date.today()).days


def _planning_phase(wedding_date: date | None) -> str | None:
    days_until = _days_until(wedding_date)
    if days_until is None:
        return None
    if days_until <= 0:
        return TaskPhase.wedding_day.value
    if days_until > 330:
        return TaskPhase.month_12.value
    if days_until > 270:
        return TaskPhase.month_10_11.value
    if days_until > 210:
        return TaskPhase.month_8_9.value
    if days_until > 150:
        return TaskPhase.month_6_7.value
    if days_until > 90:
        return TaskPhase.month_4_5.value
    if days_until > 30:
        return TaskPhase.month_2_3.value
    return TaskPhase.month_1.value


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _serialize_wedding(wedding: Wedding) -> dict[str, Any]:
    return {
        "id": wedding.id,
        "couple_name_1": wedding.couple_name_1,
        "couple_name_2": wedding.couple_name_2,
        "couple_side_1": wedding.couple_side_1,
        "couple_side_2": wedding.couple_side_2,
        "date": _serialize_date(wedding.date),
        "location": wedding.location,
        "currency": wedding.currency,
        "timezone": wedding.timezone,
        "total_budget": _serialize_decimal(wedding.total_budget),
        "theme": wedding.theme,
        "status": wedding.status.value,
        "created_at": _serialize_datetime(wedding.created_at),
        "updated_at": _serialize_datetime(wedding.updated_at),
    }


def _serialize_module(module: WeddingModule) -> dict[str, Any]:
    return {
        "id": module.id,
        "module_name": module.module_name,
        "display_order": module.display_order,
        "activated_at": _serialize_datetime(module.activated_at),
    }


def _serialize_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _serialize_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _serialize_decimal(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _serialize_scalar(value: Any) -> Any:
    return _json_safe(value)


log_activity = _log_activity


__all__ = [
    "AuthorizationError",
    "NotFoundError",
    "ServiceError",
    "ValidationError",
    "check_membership",
    "check_write_permission",
    "create_wedding",
    "log_activity",
    "get_planning_overview",
    "get_wedding",
    "get_wedding_context",
    "list_weddings",
    "log_activity",
    "update_wedding",
]
