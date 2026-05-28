"""Seating domain service."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import (
    Guest,
    GuestDietaryRestriction,
    RSVPStatus,
    SeatAssignment,
    SeatingTable,
    TableType,
)
from app.services.wedding_service import (
    ServiceError,
    check_membership,
    check_write_permission,
    log_activity,
)


def _normalize_table_type(table_type: str | TableType) -> TableType:
    if isinstance(table_type, TableType):
        return table_type
    try:
        return TableType(table_type)
    except ValueError as exc:
        valid_types = ", ".join(table.value for table in TableType)
        raise ServiceError(
            f"Invalid table_type '{table_type}'. Expected one of: {valid_types}."
        ) from exc


def _serialize_dietary_restrictions(guest: Guest) -> list[str]:
    labels: list[str] = []
    for restriction in guest.dietary_restrictions:
        if restriction.dietary_option is not None:
            labels.append(restriction.dietary_option.name)
        elif restriction.custom_restriction:
            labels.append(restriction.custom_restriction)
    return labels


def _serialize_guest(guest: Guest) -> dict[str, Any]:
    return {
        "id": guest.id,
        "name": guest.name,
        "side": guest.side,
        "head_count": guest.head_count,
        "rsvp_status": guest.rsvp_status.value,
        "meal_choice": guest.meal_choice.name if guest.meal_choice else None,
        "dietary_restrictions": _serialize_dietary_restrictions(guest),
        "notes": guest.notes,
    }


def _serialize_assignment(assignment: SeatAssignment) -> dict[str, Any]:
    return {
        "assignment_id": assignment.id,
        "table_id": assignment.table_id,
        "guest": _serialize_guest(assignment.guest),
        "created_at": assignment.created_at.isoformat() if assignment.created_at else None,
    }


def _used_seats(assignments: list[SeatAssignment]) -> int:
    return sum(assignment.guest.head_count for assignment in assignments if assignment.guest)


def _serialize_table(table: SeatingTable) -> dict[str, Any]:
    active_assignments = [
        assignment
        for assignment in table.seat_assignments
        if assignment.guest is not None and assignment.guest.deleted_at is None
    ]
    used_seats = _used_seats(active_assignments)
    return {
        "id": table.id,
        "name": table.name,
        "capacity": table.capacity,
        "table_type": table.table_type.value,
        "position_x": table.position_x,
        "position_y": table.position_y,
        "assigned_guest_count": len(active_assignments),
        "assigned_seats": used_seats,
        "remaining_seats": max(table.capacity - used_seats, 0),
        "guests": [_serialize_assignment(assignment) for assignment in active_assignments],
    }


async def _get_table_with_guests(
    db: AsyncSession, wedding_id: int, table_id: int
) -> SeatingTable | None:
    result = await db.execute(
        select(SeatingTable)
        .where(SeatingTable.id == table_id, SeatingTable.wedding_id == wedding_id)
        .options(
            selectinload(SeatingTable.seat_assignments)
            .selectinload(SeatAssignment.guest)
            .selectinload(Guest.meal_choice),
            selectinload(SeatingTable.seat_assignments)
            .selectinload(SeatAssignment.guest)
            .selectinload(Guest.dietary_restrictions)
            .selectinload(GuestDietaryRestriction.dietary_option),
        )
    )
    return result.scalar_one_or_none()


async def _list_tables_with_guests(
    db: AsyncSession, wedding_id: int
) -> list[SeatingTable]:
    result = await db.execute(
        select(SeatingTable)
        .where(SeatingTable.wedding_id == wedding_id)
        .order_by(SeatingTable.name.asc(), SeatingTable.id.asc())
        .options(
            selectinload(SeatingTable.seat_assignments)
            .selectinload(SeatAssignment.guest)
            .selectinload(Guest.meal_choice),
            selectinload(SeatingTable.seat_assignments)
            .selectinload(SeatAssignment.guest)
            .selectinload(Guest.dietary_restrictions)
            .selectinload(GuestDietaryRestriction.dietary_option),
        )
    )
    return list(result.scalars().all())


async def _get_guest(db: AsyncSession, wedding_id: int, guest_id: int) -> Guest | None:
    result = await db.execute(
        select(Guest)
        .where(
            Guest.id == guest_id,
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
        )
        .options(
            selectinload(Guest.meal_choice),
            selectinload(Guest.dietary_restrictions).selectinload(
                GuestDietaryRestriction.dietary_option
            ),
            selectinload(Guest.seat_assignment),
        )
    )
    return result.scalar_one_or_none()


def _build_dietary_mix(guests: list[Guest]) -> dict[str, int]:
    dietary_mix: dict[str, int] = defaultdict(int)
    for guest in guests:
        labels = _serialize_dietary_restrictions(guest)
        if not labels:
            dietary_mix["none"] += guest.head_count
            continue
        for label in labels:
            dietary_mix[label] += guest.head_count
    return dict(sorted(dietary_mix.items(), key=lambda item: item[0]))


async def get_seating_chart(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)

    tables = await _list_tables_with_guests(db, wedding_id)
    total_attending_result = await db.execute(
        select(func.coalesce(func.sum(Guest.head_count), 0)).where(
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
            Guest.rsvp_status == RSVPStatus.attending,
        )
    )
    total_attending = int(total_attending_result.scalar_one())

    serialized_tables = [_serialize_table(table) for table in tables]
    total_seated = sum(table["assigned_seats"] for table in serialized_tables)

    return {
        "tables": serialized_tables,
        "summary": {
            "total_seated": total_seated,
            "total_attending": total_attending,
            "tables_count": len(serialized_tables),
        },
    }


async def get_table_details(
    db: AsyncSession, wedding_id: int, user_id: int, table_id: int
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)
    table = await _get_table_with_guests(db, wedding_id, table_id)
    if table is None:
        raise ServiceError("Table not found.", status_code=404)

    active_assignments = [
        assignment
        for assignment in table.seat_assignments
        if assignment.guest is not None and assignment.guest.deleted_at is None
    ]
    guests = [assignment.guest for assignment in active_assignments]
    used_seats = _used_seats(active_assignments)

    return {
        "table": {
            "id": table.id,
            "name": table.name,
            "capacity": table.capacity,
            "table_type": table.table_type.value,
            "position_x": table.position_x,
            "position_y": table.position_y,
            "seated_count": used_seats,
            "remaining_capacity": max(table.capacity - used_seats, 0),
        },
        "guests": [_serialize_guest(guest) for guest in guests],
        "dietary_mix": _build_dietary_mix(guests),
    }


async def add_table(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    name: str,
    capacity: int,
    table_type: str | TableType = "round",
    position_x: int | None = None,
    position_y: int | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    if capacity <= 0:
        raise ServiceError("Table capacity must be greater than 0.")

    cleaned_name = name.strip()
    if not cleaned_name:
        raise ServiceError("Table name is required.")

    table = SeatingTable(
        wedding_id=wedding_id,
        name=cleaned_name,
        capacity=capacity,
        table_type=_normalize_table_type(table_type),
        position_x=position_x,
        position_y=position_y,
    )
    db.add(table)
    await db.flush()

    await log_activity(
        db,
        wedding_id,
        user_id,
        action="seating_table_created",
        entity_type="seating_table",
        entity_id=table.id,
        changes={
            "name": table.name,
            "capacity": table.capacity,
            "table_type": table.table_type.value,
            "position_x": table.position_x,
            "position_y": table.position_y,
        },
    )
    await db.commit()
    await db.refresh(table)

    return {
        "table": {
            "id": table.id,
            "name": table.name,
            "capacity": table.capacity,
            "table_type": table.table_type.value,
            "position_x": table.position_x,
            "position_y": table.position_y,
            "remaining_seats": table.capacity,
        }
    }


async def update_table(
    db: AsyncSession, wedding_id: int, user_id: int, table_id: int, **fields: Any
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    table = await _get_table_with_guests(db, wedding_id, table_id)
    if table is None:
        raise ServiceError("Table not found.", status_code=404)

    allowed_fields = {"name", "capacity", "table_type", "position_x", "position_y"}
    unknown_fields = set(fields) - allowed_fields
    if unknown_fields:
        unknown = ", ".join(sorted(unknown_fields))
        raise ServiceError(f"Unsupported table fields: {unknown}.")

    active_assignments = [
        assignment
        for assignment in table.seat_assignments
        if assignment.guest is not None and assignment.guest.deleted_at is None
    ]
    occupied_seats = _used_seats(active_assignments)
    changes: dict[str, dict[str, Any]] = {}

    if "name" in fields and fields["name"] is not None:
        new_name = fields["name"].strip()
        if not new_name:
            raise ServiceError("Table name is required.")
        if new_name != table.name:
            changes["name"] = {"from": table.name, "to": new_name}
            table.name = new_name

    if "capacity" in fields and fields["capacity"] is not None:
        new_capacity = int(fields["capacity"])
        if new_capacity <= 0:
            raise ServiceError("Table capacity must be greater than 0.")
        if new_capacity < occupied_seats:
            raise ServiceError(
                "Table capacity cannot be less than the number of already seated guests."
            )
        if new_capacity != table.capacity:
            changes["capacity"] = {"from": table.capacity, "to": new_capacity}
            table.capacity = new_capacity

    if "table_type" in fields and fields["table_type"] is not None:
        new_type = _normalize_table_type(fields["table_type"])
        if new_type != table.table_type:
            changes["table_type"] = {
                "from": table.table_type.value,
                "to": new_type.value,
            }
            table.table_type = new_type

    for position_field in ("position_x", "position_y"):
        if position_field in fields:
            new_value = fields[position_field]
            if new_value != getattr(table, position_field):
                changes[position_field] = {
                    "from": getattr(table, position_field),
                    "to": new_value,
                }
                setattr(table, position_field, new_value)

    if changes:
        await log_activity(
            db,
            wedding_id,
            user_id,
            action="seating_table_updated",
            entity_type="seating_table",
            entity_id=table.id,
            changes=changes,
        )
        await db.commit()
        await db.refresh(table)

    return {"table": _serialize_table(table)}


async def remove_table(
    db: AsyncSession, wedding_id: int, user_id: int, table_id: int
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    table = await _get_table_with_guests(db, wedding_id, table_id)
    if table is None:
        raise ServiceError("Table not found.", status_code=404)

    active_assignments = [
        assignment
        for assignment in table.seat_assignments
        if assignment.guest is not None and assignment.guest.deleted_at is None
    ]
    removed_summary = {
        "id": table.id,
        "name": table.name,
        "capacity": table.capacity,
        "removed_assignments": len(active_assignments),
        "removed_seats": _used_seats(active_assignments),
    }

    await log_activity(
        db,
        wedding_id,
        user_id,
        action="seating_table_deleted",
        entity_type="seating_table",
        entity_id=table.id,
        changes=removed_summary,
    )
    await db.delete(table)
    await db.commit()

    return {"deleted": True, "table": removed_summary}


async def assign_seat(
    db: AsyncSession, wedding_id: int, user_id: int, guest_id: int, table_id: int
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    guest = await _get_guest(db, wedding_id, guest_id)
    if guest is None:
        raise ServiceError("Guest not found.", status_code=404)
    if guest.rsvp_status != RSVPStatus.attending:
        raise ServiceError("Only attending guests can be assigned to a table.")
    if guest.seat_assignment is not None:
        raise ServiceError("Guest is already assigned to a table.")

    table = await _get_table_with_guests(db, wedding_id, table_id)
    if table is None:
        raise ServiceError("Table not found.", status_code=404)

    occupied_seats = _used_seats(
        [
            assignment
            for assignment in table.seat_assignments
            if assignment.guest is not None and assignment.guest.deleted_at is None
        ]
    )
    remaining_seats = table.capacity - occupied_seats
    if guest.head_count > remaining_seats:
        raise ServiceError("Table does not have enough remaining capacity.")

    assignment = SeatAssignment(guest_id=guest.id, table_id=table.id)
    db.add(assignment)
    await db.flush()

    await log_activity(
        db,
        wedding_id,
        user_id,
        action="seat_assigned",
        entity_type="seat_assignment",
        entity_id=assignment.id,
        changes={
            "guest_id": guest.id,
            "guest_name": guest.name,
            "table_id": table.id,
            "table_name": table.name,
            "seats_used": guest.head_count,
        },
    )
    await db.commit()
    await db.refresh(assignment)

    return {
        "assignment": {
            "id": assignment.id,
            "guest": _serialize_guest(guest),
            "table": {
                "id": table.id,
                "name": table.name,
                "capacity": table.capacity,
                "remaining_seats": remaining_seats - guest.head_count,
            },
        }
    }


async def remove_seat(
    db: AsyncSession, wedding_id: int, user_id: int, guest_id: int
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    result = await db.execute(
        select(SeatAssignment)
        .join(SeatAssignment.guest)
        .join(SeatAssignment.table)
        .where(
            Guest.id == guest_id,
            Guest.wedding_id == wedding_id,
            SeatingTable.wedding_id == wedding_id,
        )
        .options(
            selectinload(SeatAssignment.guest).selectinload(Guest.meal_choice),
            selectinload(SeatAssignment.guest)
            .selectinload(Guest.dietary_restrictions)
            .selectinload(GuestDietaryRestriction.dietary_option),
            selectinload(SeatAssignment.table),
        )
    )
    assignment = result.scalar_one_or_none()
    if assignment is None:
        raise ServiceError("Guest is not assigned to a table.", status_code=404)

    response = {
        "deleted": True,
        "assignment": {
            "id": assignment.id,
            "guest": _serialize_guest(assignment.guest),
            "table": {
                "id": assignment.table.id,
                "name": assignment.table.name,
            },
        },
    }

    await log_activity(
        db,
        wedding_id,
        user_id,
        action="seat_removed",
        entity_type="seat_assignment",
        entity_id=assignment.id,
        changes={
            "guest_id": assignment.guest.id,
            "guest_name": assignment.guest.name,
            "table_id": assignment.table.id,
            "table_name": assignment.table.name,
            "seats_freed": assignment.guest.head_count,
        },
    )
    await db.delete(assignment)
    await db.commit()

    return response


async def get_unseated_guests(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)
    result = await db.execute(
        select(Guest)
        .where(
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
            Guest.rsvp_status == RSVPStatus.attending,
            ~Guest.seat_assignment.has(),
        )
        .order_by(Guest.side.asc(), Guest.name.asc(), Guest.id.asc())
        .options(
            selectinload(Guest.meal_choice),
            selectinload(Guest.dietary_restrictions).selectinload(
                GuestDietaryRestriction.dietary_option
            ),
        )
    )
    guests = list(result.scalars().all())
    return {
        "guests": [_serialize_guest(guest) for guest in guests],
        "summary": {
            "total_unseated_guests": len(guests),
            "total_unseated_seats": sum(guest.head_count for guest in guests),
        },
    }


def _first_table_with_capacity(
    tables: list[dict[str, Any]], required_seats: int, start_index: int = 0
) -> int | None:
    for index in range(start_index, len(tables)):
        if tables[index]["remaining_after_suggestion"] >= required_seats:
            return index
    return None


def _add_proposed_guest(table_state: dict[str, Any], guest: Guest) -> None:
    table_state["proposed_guests"].append(_serialize_guest(guest))
    table_state["proposed_seated"] += guest.head_count
    table_state["remaining_after_suggestion"] -= guest.head_count
    table_state["side_counts"][guest.side] += guest.head_count


def _suggest_by_side(
    table_states: list[dict[str, Any]], unseated_guests: list[Guest]
) -> list[Guest]:
    grouped: dict[str, list[Guest]] = defaultdict(list)
    for guest in unseated_guests:
        grouped[guest.side].append(guest)

    current_table_index = 0
    unassigned: list[Guest] = []
    for side in sorted(grouped):
        for guest in grouped[side]:
            table_index = _first_table_with_capacity(
                table_states, guest.head_count, current_table_index
            )
            if table_index is None:
                unassigned.append(guest)
                continue
            _add_proposed_guest(table_states[table_index], guest)
            current_table_index = table_index
            if table_states[table_index]["remaining_after_suggestion"] == 0:
                current_table_index += 1
    return unassigned


def _pick_mixed_guest(
    table_state: dict[str, Any], queues: dict[str, deque[Guest]]
) -> tuple[str, Guest] | None:
    candidates: list[tuple[int, int, str, Guest]] = []
    for side, guests in queues.items():
        if not guests:
            continue
        fitting_guest = next(
            (
                guest
                for guest in guests
                if guest.head_count <= table_state["remaining_after_suggestion"]
            ),
            None,
        )
        if fitting_guest is None:
            continue
        candidates.append(
            (
                table_state["side_counts"].get(side, 0),
                -len(guests),
                side,
                fitting_guest,
            )
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3].name, item[3].id))
    _, _, side, guest = candidates[0]
    return side, guest


def _suggest_mixed(table_states: list[dict[str, Any]], unseated_guests: list[Guest]) -> list[Guest]:
    grouped: dict[str, deque[Guest]] = defaultdict(deque)
    for guest in unseated_guests:
        grouped[guest.side].append(guest)

    stalled_rounds = 0
    table_index = 0
    while any(grouped.values()) and stalled_rounds < len(table_states):
        if not table_states:
            break
        table_state = table_states[table_index % len(table_states)]
        selection = _pick_mixed_guest(table_state, grouped)
        if selection is None:
            stalled_rounds += 1
        else:
            stalled_rounds = 0
            selected_side, guest = selection
            grouped[selected_side].remove(guest)
            _add_proposed_guest(table_state, guest)
        table_index += 1

    unassigned: list[Guest] = []
    for guests in grouped.values():
        unassigned.extend(list(guests))
    unassigned.sort(key=lambda guest: (guest.side, guest.name, guest.id))
    return unassigned


async def suggest_seating(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    strategy: str = "by_side",
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)
    if strategy not in {"by_side", "mixed"}:
        raise ServiceError("Unsupported seating strategy.")

    tables = await _list_tables_with_guests(db, wedding_id)
    unseated_result = await db.execute(
        select(Guest)
        .where(
            Guest.wedding_id == wedding_id,
            Guest.deleted_at.is_(None),
            Guest.rsvp_status == RSVPStatus.attending,
            ~Guest.seat_assignment.has(),
        )
        .order_by(Guest.side.asc(), Guest.name.asc(), Guest.id.asc())
        .options(
            selectinload(Guest.meal_choice),
            selectinload(Guest.dietary_restrictions).selectinload(
                GuestDietaryRestriction.dietary_option
            ),
        )
    )
    unseated_guests = list(unseated_result.scalars().all())

    table_states: list[dict[str, Any]] = []
    for table in tables:
        current_assignments = [
            assignment
            for assignment in table.seat_assignments
            if assignment.guest is not None and assignment.guest.deleted_at is None
        ]
        side_counts: dict[str, int] = defaultdict(int)
        for assignment in current_assignments:
            side_counts[assignment.guest.side] += assignment.guest.head_count
        used_seats = _used_seats(current_assignments)
        table_states.append(
            {
                "id": table.id,
                "name": table.name,
                "capacity": table.capacity,
                "table_type": table.table_type.value,
                "position_x": table.position_x,
                "position_y": table.position_y,
                "current_guests": [_serialize_assignment(assignment) for assignment in current_assignments],
                "current_seated": used_seats,
                "remaining_before_suggestion": max(table.capacity - used_seats, 0),
                "remaining_after_suggestion": max(table.capacity - used_seats, 0),
                "proposed_seated": 0,
                "proposed_guests": [],
                "side_counts": side_counts,
            }
        )

    if strategy == "by_side":
        unassigned = _suggest_by_side(table_states, unseated_guests)
    else:
        unassigned = _suggest_mixed(table_states, unseated_guests)

    serialized_tables = []
    for table in table_states:
        serialized_tables.append(
            {
                "id": table["id"],
                "name": table["name"],
                "capacity": table["capacity"],
                "table_type": table["table_type"],
                "position_x": table["position_x"],
                "position_y": table["position_y"],
                "current_guests": table["current_guests"],
                "current_seated": table["current_seated"],
                "remaining_before_suggestion": table["remaining_before_suggestion"],
                "proposed_guests": table["proposed_guests"],
                "proposed_seated": table["proposed_seated"],
                "remaining_after_suggestion": table["remaining_after_suggestion"],
            }
        )

    return {
        "strategy": strategy,
        "tables": serialized_tables,
        "unassigned_guests": [_serialize_guest(guest) for guest in unassigned],
        "summary": {
            "total_tables": len(serialized_tables),
            "total_proposed_seated": sum(
                table["proposed_seated"] for table in serialized_tables
            ),
            "total_unassigned_seats": sum(guest.head_count for guest in unassigned),
        },
    }
