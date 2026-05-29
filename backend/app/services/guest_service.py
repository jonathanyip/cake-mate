from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import (
    DietaryOption,
    Guest,
    GuestDietaryRestriction,
    InvitationStatus,
    MealOption,
    RSVPStatus,
    SeatAssignment,
    SeatingTable,
    Wedding,
    WeddingActivity,
    WeddingMember,
)
from app.services.wedding_service import ServiceError, check_write_permission


GUEST_LOAD_OPTIONS = (
    selectinload(Guest.meal_choice),
    selectinload(Guest.dietary_restrictions).selectinload(
        GuestDietaryRestriction.dietary_option
    ),
    selectinload(Guest.seat_assignment).selectinload(SeatAssignment.table),
)


async def _check_read_permission(
    db: AsyncSession, wedding_id: int, user_id: int
) -> WeddingMember:
    wedding = await db.scalar(select(Wedding).where(Wedding.id == wedding_id))
    if wedding is None:
        raise ServiceError("Wedding not found", status_code=404)

    member = await db.scalar(
        select(WeddingMember).where(
            WeddingMember.wedding_id == wedding_id,
            WeddingMember.user_id == user_id,
        )
    )
    if member is None:
        raise ServiceError("Wedding access denied", status_code=403)
    return member


def _serialize_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _serialize_decimal(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(val) for key, val in value.items()}
    return value


def _coerce_enum(enum_cls: type[Enum], value: Any, field_name: str):
    if value is None or isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError as exc:
        allowed = ", ".join(member.value for member in enum_cls)
        raise ServiceError(
            f"Invalid {field_name}. Expected one of: {allowed}", status_code=400
        ) from exc


def _coerce_head_count(value: Any) -> int:
    try:
        head_count = int(value)
    except (TypeError, ValueError) as exc:
        raise ServiceError("head_count must be an integer", status_code=400) from exc
    if head_count < 1:
        raise ServiceError("head_count must be at least 1", status_code=400)
    return head_count


def _require_text(value: Any, field_name: str) -> str:
    if value is None:
        raise ServiceError(f"{field_name} is required", status_code=400)
    text = str(value).strip()
    if not text:
        raise ServiceError(f"{field_name} is required", status_code=400)
    return text


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
    return bool(value)


async def _log_activity(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict | None = None,
) -> None:
    db.add(
        WeddingActivity(
            wedding_id=wedding_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=_jsonable(changes or {}),
        )
    )


async def _resolve_meal_option_id(
    db: AsyncSession, wedding_id: int, meal_choice: Any
) -> int | None:
    if meal_choice in (None, ""):
        return None

    option = None
    if isinstance(meal_choice, dict):
        meal_choice = meal_choice.get("id") or meal_choice.get("meal_choice_id")

    if isinstance(meal_choice, str):
        stripped = meal_choice.strip()
        if not stripped:
            return None
        if stripped.isdigit():
            meal_choice = int(stripped)
        else:
            option = await db.scalar(
                select(MealOption).where(
                    MealOption.wedding_id == wedding_id,
                    func.lower(MealOption.name) == stripped.lower(),
                )
            )
    if option is None and isinstance(meal_choice, int):
        option = await db.scalar(
            select(MealOption).where(
                MealOption.id == meal_choice,
                MealOption.wedding_id == wedding_id,
            )
        )

    if option is None:
        raise ServiceError("Meal option not found for wedding", status_code=404)
    return option.id


async def _set_dietary_restrictions(
    db: AsyncSession,
    guest: Guest,
    wedding_id: int,
    dietary_restrictions: list[Any] | None,
) -> None:
    if dietary_restrictions is None:
        return
    if not isinstance(dietary_restrictions, list):
        raise ServiceError("dietary_restrictions must be a list", status_code=400)

    if guest.id is None:
        await db.flush()
    await db.execute(
        delete(GuestDietaryRestriction).where(
            GuestDietaryRestriction.guest_id == guest.id
        )
    )

    for item in dietary_restrictions:
        dietary_option_id = None
        custom_restriction = None

        if isinstance(item, int):
            dietary_option_id = item
        elif isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            if text.isdigit():
                dietary_option_id = int(text)
            else:
                custom_restriction = text
        elif isinstance(item, dict):
            dietary_option_id = item.get("dietary_option_id") or item.get("id")
            custom_restriction = item.get("custom_restriction") or item.get("name")
        else:
            raise ServiceError(
                "Unsupported dietary restriction payload", status_code=400
            )

        if dietary_option_id is not None:
            option = await db.scalar(
                select(DietaryOption).where(
                    DietaryOption.id == int(dietary_option_id),
                    DietaryOption.wedding_id == wedding_id,
                )
            )
            if option is None:
                raise ServiceError(
                    "Dietary option not found for wedding", status_code=404
                )
            db.add(
                GuestDietaryRestriction(
                    guest_id=guest.id,
                    dietary_option_id=option.id,
                )
            )
            continue

        if custom_restriction:
            db.add(
                GuestDietaryRestriction(
                    guest_id=guest.id,
                    custom_restriction=custom_restriction.strip(),
                )
            )


async def _get_guest_or_error(
    db: AsyncSession, wedding_id: int, guest_id: int
) -> Guest:
    guest = await db.scalar(
        select(Guest)
        .where(
            Guest.id == guest_id,
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
        )
        .options(*GUEST_LOAD_OPTIONS)
        .execution_options(populate_existing=True)
    )
    if guest is None:
        raise ServiceError("Guest not found", status_code=404)
    return guest


def _serialize_meal_option(option: MealOption) -> dict[str, Any]:
    return {
        "id": option.id,
        "wedding_id": option.wedding_id,
        "name": option.name,
        "description": option.description,
        "cost_per_person": _serialize_decimal(option.cost_per_person),
    }


def _serialize_dietary_option(option: DietaryOption) -> dict[str, Any]:
    return {
        "id": option.id,
        "wedding_id": option.wedding_id,
        "name": option.name,
    }


def _serialize_guest(guest: Guest) -> dict[str, Any]:
    seat_assignment = None
    if guest.seat_assignment is not None:
        table: SeatingTable | None = guest.seat_assignment.table
        seat_assignment = {
            "id": guest.seat_assignment.id,
            "table_id": guest.seat_assignment.table_id,
            "table_name": table.name if table else None,
        }

    dietary_restrictions = []
    for restriction in guest.dietary_restrictions:
        dietary_restrictions.append(
            {
                "id": restriction.id,
                "dietary_option_id": restriction.dietary_option_id,
                "dietary_option": _serialize_dietary_option(restriction.dietary_option)
                if restriction.dietary_option
                else None,
                "custom_restriction": restriction.custom_restriction,
            }
        )

    return {
        "id": guest.id,
        "wedding_id": guest.wedding_id,
        "name": guest.name,
        "side": guest.side,
        "head_count": guest.head_count,
        "email": guest.email,
        "phone": guest.phone,
        "address": guest.address,
        "invitation_status": guest.invitation_status.value,
        "rsvp_status": guest.rsvp_status.value,
        "meal_choice_id": guest.meal_choice_id,
        "meal_choice": _serialize_meal_option(guest.meal_choice)
        if guest.meal_choice
        else None,
        "dietary_restrictions": dietary_restrictions,
        "notes": guest.notes,
        "extra": guest.extra,
        "seat_assignment": seat_assignment,
        "created_at": _serialize_datetime(guest.created_at),
        "updated_at": _serialize_datetime(guest.updated_at),
        "deleted_at": _serialize_datetime(guest.deleted_at),
    }


async def add_guest(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    name: str,
    side: str,
    head_count: int = 1,
    email: str | None = None,
    phone: str | None = None,
    address: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    guest = Guest(
        wedding_id=wedding_id,
        name=_require_text(name, "name"),
        side=_require_text(side, "side"),
        head_count=_coerce_head_count(head_count),
        email=email,
        phone=phone,
        address=address,
        notes=notes,
    )

    try:
        db.add(guest)
        await db.flush()
        await _log_activity(
            db,
            wedding_id,
            user_id,
            "created",
            "guest",
            guest.id,
            {
                "guest": {
                    "id": guest.id,
                    "name": guest.name,
                    "side": guest.side,
                    "head_count": guest.head_count,
                    "email": guest.email,
                    "phone": guest.phone,
                    "address": guest.address,
                    "notes": guest.notes,
                    "invitation_status": guest.invitation_status.value,
                    "rsvp_status": guest.rsvp_status.value,
                }
            },
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return await get_guest(db, wedding_id, guest.id, user_id)


async def add_guests_bulk(
    db: AsyncSession, wedding_id: int, user_id: int, guests: list[dict]
) -> list[dict[str, Any]]:
    await check_write_permission(db, wedding_id, user_id)
    if not isinstance(guests, list):
        raise ServiceError("guests must be a list", status_code=400)
    if not guests:
        return []

    created_ids: list[int] = []
    try:
        for payload in guests:
            if not isinstance(payload, dict):
                raise ServiceError("Each guest must be an object", status_code=400)

            invitation_status = _coerce_enum(
                InvitationStatus,
                payload.get("invitation_status", InvitationStatus.not_sent),
                "invitation_status",
            )
            rsvp_status = _coerce_enum(
                RSVPStatus,
                payload.get("rsvp_status", RSVPStatus.pending),
                "rsvp_status",
            )
            if invitation_status == InvitationStatus.invited:
                raise ServiceError(
                    "Cannot set invitation_status to invited before save_the_date_sent",
                    status_code=400,
                )

            meal_choice_id = None
            if "meal_choice_id" in payload or "meal_choice" in payload:
                if rsvp_status != RSVPStatus.attending:
                    raise ServiceError(
                        "Cannot set meal choice unless RSVP is attending",
                        status_code=400,
                    )
                meal_choice_id = await _resolve_meal_option_id(
                    db,
                    wedding_id,
                    payload.get("meal_choice_id", payload.get("meal_choice")),
                )

            guest = Guest(
                wedding_id=wedding_id,
                name=_require_text(payload.get("name"), "name"),
                side=_require_text(payload.get("side"), "side"),
                head_count=_coerce_head_count(payload.get("head_count", 1)),
                email=payload.get("email"),
                phone=payload.get("phone"),
                address=payload.get("address"),
                notes=payload.get("notes"),
                extra=payload.get("extra"),
                invitation_status=invitation_status,
                rsvp_status=rsvp_status,
                meal_choice_id=meal_choice_id,
            )
            db.add(guest)
            await db.flush()
            await _set_dietary_restrictions(
                db,
                guest,
                wedding_id,
                payload.get("dietary_restrictions"),
            )
            await _log_activity(
                db,
                wedding_id,
                user_id,
                "created",
                "guest",
                guest.id,
                {"guest": payload},
            )
            created_ids.append(guest.id)

        await db.commit()
    except Exception:
        await db.rollback()
        raise

    result = await db.scalars(
        select(Guest)
        .where(
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
            Guest.id.in_(created_ids),
        )
        .options(*GUEST_LOAD_OPTIONS)
        .execution_options(populate_existing=True)
    )
    guest_map = {guest.id: _serialize_guest(guest) for guest in result.unique().all()}
    return [guest_map[guest_id] for guest_id in created_ids if guest_id in guest_map]


async def get_guest_list(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    filters: dict | None = None,
) -> list[dict[str, Any]]:
    await _check_read_permission(db, wedding_id, user_id)
    filters = filters or {}

    stmt = (
        select(Guest)
        .where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
        .options(*GUEST_LOAD_OPTIONS)
        .execution_options(populate_existing=True)
        .order_by(Guest.created_at, Guest.id)
    )

    if filters.get("side"):
        stmt = stmt.where(Guest.side == filters["side"])
    if filters.get("rsvp_status"):
        stmt = stmt.where(
            Guest.rsvp_status
            == _coerce_enum(RSVPStatus, filters["rsvp_status"], "rsvp_status")
        )
    if filters.get("invitation_status"):
        stmt = stmt.where(
            Guest.invitation_status
            == _coerce_enum(
                InvitationStatus,
                filters["invitation_status"],
                "invitation_status",
            )
        )
    if filters.get("meal_choice") not in (None, ""):
        meal_filter = filters["meal_choice"]
        if isinstance(meal_filter, str) and not meal_filter.isdigit():
            stmt = stmt.join(MealOption, Guest.meal_choice_id == MealOption.id).where(
                MealOption.wedding_id == wedding_id,
                func.lower(MealOption.name) == meal_filter.lower(),
            )
        else:
            stmt = stmt.where(
                Guest.meal_choice_id == int(meal_filter)
                if meal_filter is not None
                else Guest.meal_choice_id.is_(None)
            )
    if "has_dietary" in filters:
        has_dietary = _coerce_bool(filters["has_dietary"])
        stmt = stmt.where(
            Guest.dietary_restrictions.any()
            if has_dietary
            else ~Guest.dietary_restrictions.any()
        )

    result = await db.scalars(stmt)
    return [_serialize_guest(guest) for guest in result.unique().all()]


async def get_guest(
    db: AsyncSession, wedding_id: int, guest_id: int, user_id: int
) -> dict[str, Any]:
    await _check_read_permission(db, wedding_id, user_id)
    guest = await _get_guest_or_error(db, wedding_id, guest_id)
    return _serialize_guest(guest)


async def update_guest(
    db: AsyncSession,
    wedding_id: int,
    guest_id: int,
    user_id: int,
    **fields,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    guest = await _get_guest_or_error(db, wedding_id, guest_id)
    if not fields:
        return _serialize_guest(guest)

    if "meal_choice" in fields and "meal_choice_id" not in fields:
        fields["meal_choice_id"] = fields.pop("meal_choice")

    original = {
        "name": guest.name,
        "side": guest.side,
        "head_count": guest.head_count,
        "email": guest.email,
        "phone": guest.phone,
        "address": guest.address,
        "notes": guest.notes,
        "invitation_status": guest.invitation_status.value,
        "rsvp_status": guest.rsvp_status.value,
        "meal_choice_id": guest.meal_choice_id,
        "seat_assignment_id": guest.seat_assignment.id if guest.seat_assignment else None,
    }

    new_invitation_status = (
        _coerce_enum(
            InvitationStatus, fields["invitation_status"], "invitation_status"
        )
        if "invitation_status" in fields
        else guest.invitation_status
    )
    if (
        new_invitation_status == InvitationStatus.invited
        and guest.invitation_status not in {InvitationStatus.save_the_date_sent, InvitationStatus.invited}
    ):
        raise ServiceError(
            "Cannot set invitation_status to invited before save_the_date_sent",
            status_code=400,
        )

    new_rsvp_status = (
        _coerce_enum(RSVPStatus, fields["rsvp_status"], "rsvp_status")
        if "rsvp_status" in fields
        else guest.rsvp_status
    )

    meal_choice_id = guest.meal_choice_id
    if "meal_choice_id" in fields:
        if new_rsvp_status != RSVPStatus.attending and fields["meal_choice_id"] not in (None, ""):
            raise ServiceError(
                "Cannot set meal choice unless RSVP is attending", status_code=400
            )
        meal_choice_id = await _resolve_meal_option_id(
            db, wedding_id, fields["meal_choice_id"]
        )
    elif new_rsvp_status != RSVPStatus.attending:
        meal_choice_id = None

    seat_assignment_removed = False
    if guest.rsvp_status == RSVPStatus.attending and new_rsvp_status != RSVPStatus.attending:
        if guest.seat_assignment is not None:
            await db.delete(guest.seat_assignment)
            guest.seat_assignment = None
            seat_assignment_removed = True

    if "name" in fields:
        guest.name = _require_text(fields["name"], "name")
    if "side" in fields:
        guest.side = _require_text(fields["side"], "side")
    if "head_count" in fields:
        guest.head_count = _coerce_head_count(fields["head_count"])
    if "email" in fields:
        guest.email = fields["email"]
    if "phone" in fields:
        guest.phone = fields["phone"]
    if "address" in fields:
        guest.address = fields["address"]
    if "notes" in fields:
        guest.notes = fields["notes"]
    if "extra" in fields:
        guest.extra = fields["extra"]
    if "invitation_status" in fields:
        guest.invitation_status = new_invitation_status
    if "rsvp_status" in fields:
        guest.rsvp_status = new_rsvp_status
    guest.meal_choice_id = meal_choice_id
    if meal_choice_id is None:
        guest.meal_choice = None

    try:
        if "dietary_restrictions" in fields:
            await _set_dietary_restrictions(
                db, guest, wedding_id, fields.get("dietary_restrictions")
            )
        await db.flush()
        await _log_activity(
            db,
            wedding_id,
            user_id,
            "updated",
            "guest",
            guest.id,
            {
                "before": original,
                "after": {
                    "name": guest.name,
                    "side": guest.side,
                    "head_count": guest.head_count,
                    "email": guest.email,
                    "phone": guest.phone,
                    "address": guest.address,
                    "notes": guest.notes,
                    "invitation_status": guest.invitation_status.value,
                    "rsvp_status": guest.rsvp_status.value,
                    "meal_choice_id": guest.meal_choice_id,
                    "seat_assignment_removed": seat_assignment_removed,
                },
            },
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return await get_guest(db, wedding_id, guest.id, user_id)


async def remove_guest(
    db: AsyncSession, wedding_id: int, guest_id: int, user_id: int
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    guest = await _get_guest_or_error(db, wedding_id, guest_id)

    try:
        if guest.seat_assignment is not None:
            await db.delete(guest.seat_assignment)
        guest.deleted_at = datetime.utcnow()
        await db.flush()
        await _log_activity(
            db,
            wedding_id,
            user_id,
            "deleted",
            "guest",
            guest.id,
            {"deleted_at": guest.deleted_at.isoformat()},
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {
        "id": guest.id,
        "wedding_id": guest.wedding_id,
        "deleted_at": _serialize_datetime(guest.deleted_at),
    }


async def get_guest_summary(
    db: AsyncSession, wedding_id: int, user_id: int, summary_type: str
) -> dict[str, Any]:
    await _check_read_permission(db, wedding_id, user_id)

    if summary_type == "rsvp":
        result = await db.execute(
            select(
                Guest.rsvp_status,
                func.count(Guest.id),
                func.coalesce(func.sum(Guest.head_count), 0),
            )
            .where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
            .group_by(Guest.rsvp_status)
        )
        counts = {status.value: 0 for status in RSVPStatus}
        head_count_total = 0
        for status, guest_count, head_count in result.all():
            counts[status.value] = guest_count
            head_count_total += int(head_count or 0)
        counts["total_head_count"] = head_count_total
        return counts

    if summary_type == "meals":
        meal_rows = await db.execute(
            select(MealOption.name, func.count(Guest.id))
            .select_from(Guest)
            .join(MealOption, Guest.meal_choice_id == MealOption.id)
            .where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
            .group_by(MealOption.id, MealOption.name)
        )
        no_choice = await db.scalar(
            select(func.count(Guest.id)).where(
                Guest.wedding_id == wedding_id,
                Guest.deleted_at.is_(None),
                Guest.meal_choice_id.is_(None),
            )
        )
        return {
            "choices": {name: count for name, count in meal_rows.all()},
            "without_choice": int(no_choice or 0),
        }

    if summary_type == "dietary":
        rows = await db.execute(
            select(
                DietaryOption.name,
                GuestDietaryRestriction.custom_restriction,
                func.count(GuestDietaryRestriction.id),
            )
            .select_from(GuestDietaryRestriction)
            .join(Guest, Guest.id == GuestDietaryRestriction.guest_id)
            .outerjoin(
                DietaryOption,
                DietaryOption.id == GuestDietaryRestriction.dietary_option_id,
            )
            .where(Guest.wedding_id == wedding_id, Guest.deleted_at.is_(None))
            .group_by(DietaryOption.name, GuestDietaryRestriction.custom_restriction)
        )
        counts: dict[str, int] = {}
        for option_name, custom_restriction, count in rows.all():
            key = option_name or custom_restriction
            if key:
                counts[key] = count
        return {"restrictions": counts}

    raise ServiceError("Unsupported summary_type", status_code=400)


async def get_meal_options(
    db: AsyncSession, wedding_id: int, user_id: int
) -> list[dict[str, Any]]:
    await _check_read_permission(db, wedding_id, user_id)
    result = await db.scalars(
        select(MealOption)
        .where(MealOption.wedding_id == wedding_id)
        .order_by(MealOption.id)
    )
    return [_serialize_meal_option(option) for option in result.all()]


async def set_meal_options(
    db: AsyncSession, wedding_id: int, user_id: int, options: list[dict]
) -> list[dict[str, Any]]:
    await check_write_permission(db, wedding_id, user_id)
    if not isinstance(options, list):
        raise ServiceError("options must be a list", status_code=400)

    try:
        for payload in options:
            if not isinstance(payload, dict):
                raise ServiceError("Each meal option must be an object", status_code=400)

            option_id = payload.get("id")
            if option_id is None:
                option = MealOption(wedding_id=wedding_id, name="")
                db.add(option)
                action = "created"
            else:
                option = await db.scalar(
                    select(MealOption).where(
                        MealOption.id == option_id,
                        MealOption.wedding_id == wedding_id,
                    )
                )
                if option is None:
                    raise ServiceError("Meal option not found", status_code=404)
                action = "updated"

            option.name = _require_text(payload.get("name"), "name")
            option.description = payload.get("description")
            option.cost_per_person = (
                Decimal(str(payload["cost_per_person"]))
                if payload.get("cost_per_person") is not None
                else None
            )
            await db.flush()
            await _log_activity(
                db,
                wedding_id,
                user_id,
                action,
                "meal_option",
                option.id,
                {
                    "name": option.name,
                    "description": option.description,
                    "cost_per_person": option.cost_per_person,
                },
            )

        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return await get_meal_options(db, wedding_id, user_id)


async def get_dietary_options(
    db: AsyncSession, wedding_id: int, user_id: int
) -> list[dict[str, Any]]:
    await _check_read_permission(db, wedding_id, user_id)
    result = await db.scalars(
        select(DietaryOption)
        .where(DietaryOption.wedding_id == wedding_id)
        .order_by(DietaryOption.id)
    )
    return [_serialize_dietary_option(option) for option in result.all()]


async def set_dietary_options(
    db: AsyncSession, wedding_id: int, user_id: int, options: list[dict]
) -> list[dict[str, Any]]:
    await check_write_permission(db, wedding_id, user_id)
    if not isinstance(options, list):
        raise ServiceError("options must be a list", status_code=400)

    try:
        for payload in options:
            if not isinstance(payload, dict):
                raise ServiceError("Each dietary option must be an object", status_code=400)

            option_id = payload.get("id")
            if option_id is None:
                option = DietaryOption(wedding_id=wedding_id, name="")
                db.add(option)
                action = "created"
            else:
                option = await db.scalar(
                    select(DietaryOption).where(
                        DietaryOption.id == option_id,
                        DietaryOption.wedding_id == wedding_id,
                    )
                )
                if option is None:
                    raise ServiceError("Dietary option not found", status_code=404)
                action = "updated"

            option.name = _require_text(payload.get("name"), "name")
            await db.flush()
            await _log_activity(
                db,
                wedding_id,
                user_id,
                action,
                "dietary_option",
                option.id,
                {"name": option.name},
            )

        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return await get_dietary_options(db, wedding_id, user_id)
