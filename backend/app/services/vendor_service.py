"""Vendor domain service."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import BudgetCategory, Expense, PipelineStatus, Vendor
from app.services.wedding_service import (
    ServiceError,
    check_membership,
    check_write_permission,
    log_activity,
)

_PIPELINE_ORDER = [
    PipelineStatus.researching,
    PipelineStatus.contacted,
    PipelineStatus.quoted,
    PipelineStatus.booked,
    PipelineStatus.rejected,
]
_ADD_VENDOR_FIELDS = {
    "website",
    "location",
    "contact_name",
    "contact_email",
    "contact_phone",
    "estimated_cost",
    "rating",
    "pros",
    "cons",
    "notes",
}
_UPDATE_VENDOR_FIELDS = _ADD_VENDOR_FIELDS | {
    "name",
    "category",
    "actual_cost",
    "capacity",
    "extra",
    "pipeline_status",
}
_TERMINAL_STATUSES = {PipelineStatus.booked, PipelineStatus.rejected}
_NEXT_PIPELINE_STATUS = {
    PipelineStatus.researching: PipelineStatus.contacted,
    PipelineStatus.contacted: PipelineStatus.quoted,
    PipelineStatus.quoted: PipelineStatus.booked,
}


async def get_vendor_pipeline(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    category: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Return active vendors grouped by pipeline stage."""
    await check_membership(db, wedding_id, user_id)

    query = (
        select(Vendor)
        .options(selectinload(Vendor.venue_comparison))
        .where(
            Vendor.wedding_id == wedding_id,
            Vendor.deleted_at.is_(None),
        )
    )
    if category:
        query = query.where(Vendor.category == category)

    result = await db.execute(query.order_by(Vendor.name, Vendor.id))
    vendors = result.scalars().all()

    grouped = {status.value: [] for status in _PIPELINE_ORDER}
    for vendor in vendors:
        grouped[vendor.pipeline_status.value].append(_serialize_vendor(vendor))
    return grouped


async def add_vendor(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    name: str,
    category: str,
    **optional_fields: Any,
) -> dict[str, Any]:
    """Create a vendor in the researching stage."""
    await check_write_permission(db, wedding_id, user_id)
    unknown_fields = set(optional_fields) - _ADD_VENDOR_FIELDS
    if unknown_fields:
        raise ServiceError(
            f"Unsupported vendor fields: {', '.join(sorted(unknown_fields))}",
            400,
        )
    if not name.strip():
        raise ServiceError("Vendor name is required", 400)
    if not category.strip():
        raise ServiceError("Vendor category is required", 400)

    vendor = Vendor(
        wedding_id=wedding_id,
        name=name.strip(),
        category=category.strip(),
        pipeline_status=PipelineStatus.researching,
        **optional_fields,
    )
    db.add(vendor)
    await db.flush()

    await log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="vendor_added",
        entity_type="vendor",
        entity_id=vendor.id,
        changes={
            "name": vendor.name,
            "category": vendor.category,
            "pipeline_status": vendor.pipeline_status.value,
        },
    )

    await db.commit()
    await db.refresh(vendor)
    return _serialize_vendor(vendor)


async def update_vendor(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    vendor_id: int,
    **fields: Any,
) -> dict[str, Any]:
    """Update vendor details and enforce pipeline transitions."""
    await check_write_permission(db, wedding_id, user_id)
    if not fields:
        raise ServiceError("No vendor fields provided", 400)

    unknown_fields = set(fields) - _UPDATE_VENDOR_FIELDS
    if unknown_fields:
        raise ServiceError(
            f"Unsupported vendor fields: {', '.join(sorted(unknown_fields))}",
            400,
        )

    vendor = await _get_vendor_or_error(db, wedding_id, vendor_id)
    changes: dict[str, Any] = {}

    if "pipeline_status" in fields:
        new_status = _coerce_pipeline_status(fields.pop("pipeline_status"))
        _validate_pipeline_transition(vendor.pipeline_status, new_status)
        if new_status != vendor.pipeline_status:
            changes["pipeline_status"] = {
                "from": vendor.pipeline_status.value,
                "to": new_status.value,
            }
            vendor.pipeline_status = new_status

    for field_name, value in fields.items():
        if field_name in {"name", "category"} and isinstance(value, str):
            value = value.strip()
            if not value:
                raise ServiceError(f"Vendor {field_name} cannot be empty", 400)
        current_value = getattr(vendor, field_name)
        if current_value != value:
            changes[field_name] = {
                "from": _serialize_value(current_value),
                "to": _serialize_value(value),
            }
            setattr(vendor, field_name, value)

    if not changes:
        return _serialize_vendor(vendor)

    await log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="vendor_updated",
        entity_type="vendor",
        entity_id=vendor.id,
        changes=changes,
    )

    await db.commit()
    await db.refresh(vendor)
    return _serialize_vendor(vendor)


async def book_vendor(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    vendor_id: int,
) -> dict[str, Any]:
    """Book a quoted vendor and ensure a linked expense exists."""
    await check_write_permission(db, wedding_id, user_id)
    vendor = await _get_vendor_or_error(db, wedding_id, vendor_id)

    if vendor.estimated_cost is None and vendor.actual_cost is None:
        raise ServiceError("Vendor must have a quote before booking", 400)

    _validate_pipeline_transition(vendor.pipeline_status, PipelineStatus.booked)
    expense_created = False

    if vendor.pipeline_status != PipelineStatus.booked:
        vendor.pipeline_status = PipelineStatus.booked

    category = await _get_or_create_budget_category(db, wedding_id, vendor.category)
    await db.flush()

    expense = await db.scalar(
        select(Expense).where(
            Expense.wedding_id == wedding_id,
            Expense.vendor_id == vendor.id,
        )
    )
    if expense is None:
        expense = Expense(
            wedding_id=wedding_id,
            item_name=vendor.name,
            category_id=category.id,
            vendor_id=vendor.id,
            estimated_cost=vendor.estimated_cost,
            actual_cost=vendor.actual_cost,
            notes=vendor.notes,
        )
        db.add(expense)
        await db.flush()
        expense_created = True

    await log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="vendor_booked",
        entity_type="vendor",
        entity_id=vendor.id,
        changes={
            "pipeline_status": vendor.pipeline_status.value,
            "expense_id": expense.id,
            "expense_created": expense_created,
        },
    )

    await db.commit()
    await db.refresh(vendor)
    return {
        **_serialize_vendor(vendor),
        "expense_created": expense_created,
        "budget_expense": _serialize_expense(expense),
        "budget_category": _serialize_budget_category(category),
    }


async def compare_vendors(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    category: str,
) -> dict[str, Any]:
    """Return all active vendors for a category in comparable form."""
    await check_membership(db, wedding_id, user_id)
    result = await db.execute(
        select(Vendor)
        .options(selectinload(Vendor.venue_comparison))
        .where(
            Vendor.wedding_id == wedding_id,
            Vendor.category == category,
            Vendor.deleted_at.is_(None),
        )
        .order_by(Vendor.rating.desc(), Vendor.estimated_cost, Vendor.name)
    )
    vendors = result.scalars().all()
    return {
        "category": category,
        "vendors": [_serialize_vendor(vendor) for vendor in vendors],
    }


async def get_vendor(
    db: AsyncSession,
    wedding_id: int,
    vendor_id: int,
    user_id: int,
) -> dict[str, Any]:
    """Return one active vendor."""
    await check_membership(db, wedding_id, user_id)
    vendor = await _get_vendor_or_error(db, wedding_id, vendor_id)
    return _serialize_vendor(vendor)


async def remove_vendor(
    db: AsyncSession,
    wedding_id: int,
    vendor_id: int,
    user_id: int,
) -> dict[str, Any]:
    """Soft-delete a vendor."""
    await check_write_permission(db, wedding_id, user_id)
    vendor = await _get_vendor_or_error(db, wedding_id, vendor_id)
    vendor.deleted_at = datetime.now(timezone.utc)

    await log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="vendor_removed",
        entity_type="vendor",
        entity_id=vendor.id,
        changes={"deleted_at": vendor.deleted_at.isoformat()},
    )

    await db.commit()
    await db.refresh(vendor)
    return _serialize_vendor(vendor)


async def _get_vendor_or_error(
    db: AsyncSession, wedding_id: int, vendor_id: int
) -> Vendor:
    result = await db.execute(
        select(Vendor)
        .options(selectinload(Vendor.venue_comparison))
        .where(
            Vendor.id == vendor_id,
            Vendor.wedding_id == wedding_id,
            Vendor.deleted_at.is_(None),
        )
    )
    vendor = result.scalar_one_or_none()
    if vendor is None:
        raise ServiceError("Vendor not found", 404)
    return vendor


async def _get_or_create_budget_category(
    db: AsyncSession, wedding_id: int, category_name: str
) -> BudgetCategory:
    category = await db.scalar(
        select(BudgetCategory).where(
            BudgetCategory.wedding_id == wedding_id,
            func.lower(BudgetCategory.name) == category_name.lower(),
        )
    )
    if category is not None:
        return category

    next_order = int(
        await db.scalar(
            select(func.coalesce(func.max(BudgetCategory.display_order), 0)).where(
                BudgetCategory.wedding_id == wedding_id
            )
        )
        or 0
    ) + 1
    category = BudgetCategory(
        wedding_id=wedding_id,
        name=category_name,
        display_order=next_order,
    )
    db.add(category)
    return category


def _coerce_pipeline_status(value: PipelineStatus | str) -> PipelineStatus:
    if isinstance(value, PipelineStatus):
        return value
    try:
        return PipelineStatus(value)
    except ValueError as exc:
        raise ServiceError(f"Invalid pipeline status: {value}", 400) from exc


def _validate_pipeline_transition(
    current_status: PipelineStatus, new_status: PipelineStatus
) -> None:
    if new_status == current_status:
        return
    if current_status in _TERMINAL_STATUSES:
        raise ServiceError(
            "Booked or rejected vendors cannot change pipeline stage",
            400,
        )
    if new_status == PipelineStatus.rejected:
        return
    if _NEXT_PIPELINE_STATUS.get(current_status) != new_status:
        raise ServiceError(
            f"Invalid pipeline transition from {current_status.value} to {new_status.value}",
            400,
        )


def _serialize_vendor(vendor: Vendor) -> dict[str, Any]:
    data = {
        "id": vendor.id,
        "wedding_id": vendor.wedding_id,
        "name": vendor.name,
        "category": vendor.category,
        "pipeline_status": vendor.pipeline_status.value,
        "estimated_cost": _serialize_value(vendor.estimated_cost),
        "actual_cost": _serialize_value(vendor.actual_cost),
        "rating": vendor.rating,
        "website": vendor.website,
        "contact_name": vendor.contact_name,
        "contact_email": vendor.contact_email,
        "contact_phone": vendor.contact_phone,
        "location": vendor.location,
        "capacity": vendor.capacity,
        "pros": vendor.pros,
        "cons": vendor.cons,
        "notes": vendor.notes,
        "extra": vendor.extra,
        "deleted_at": _serialize_value(vendor.deleted_at),
        "created_at": _serialize_value(vendor.created_at),
        "updated_at": _serialize_value(vendor.updated_at),
    }
    venue_comparison = vendor.__dict__.get("venue_comparison")
    if venue_comparison is not None:
        data["venue_comparison"] = {
            "id": venue_comparison.id,
            "vendor_id": venue_comparison.vendor_id,
            "ceremony_fee": _serialize_value(venue_comparison.ceremony_fee),
            "reception_fee": _serialize_value(venue_comparison.reception_fee),
            "per_person_cost": _serialize_value(venue_comparison.per_person_cost),
            "min_guests": venue_comparison.min_guests,
            "max_guests": venue_comparison.max_guests,
            "distance_from_city": venue_comparison.distance_from_city,
            "parking": venue_comparison.parking,
            "accommodation_on_site": venue_comparison.accommodation_on_site,
            "outdoor_option": venue_comparison.outdoor_option,
            "indoor_option": venue_comparison.indoor_option,
            "catering_included": venue_comparison.catering_included,
            "alcohol_included": venue_comparison.alcohol_included,
        }
    return data


def _serialize_expense(expense: Expense) -> dict[str, Any]:
    return {
        "id": expense.id,
        "wedding_id": expense.wedding_id,
        "item_name": expense.item_name,
        "category_id": expense.category_id,
        "estimated_cost": _serialize_value(expense.estimated_cost),
        "actual_cost": _serialize_value(expense.actual_cost),
        "due_date": _serialize_value(expense.due_date),
        "vendor_id": expense.vendor_id,
        "notes": expense.notes,
        "created_at": _serialize_value(expense.created_at),
        "updated_at": _serialize_value(expense.updated_at),
    }


def _serialize_budget_category(category: BudgetCategory) -> dict[str, Any]:
    return {
        "id": category.id,
        "wedding_id": category.wedding_id,
        "name": category.name,
        "planned_amount": _serialize_value(category.planned_amount),
        "display_order": category.display_order,
    }


def _serialize_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value
