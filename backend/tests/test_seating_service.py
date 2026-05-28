import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.guest_service import add_guest, update_guest
from app.services.seating_service import (
    add_table,
    assign_seat,
    get_seating_chart,
    get_unseated_guests,
    remove_seat,
)
from app.services.wedding_service import ServiceError

pytestmark = pytest.mark.asyncio


async def _create_attending_guest(db: AsyncSession, wedding_id: int, user_id: int, name: str, head_count: int = 1):
    guest = await add_guest(db, wedding_id, user_id, name=name, side="bride", head_count=head_count)
    return await update_guest(db, wedding_id, guest["id"], user_id, rsvp_status="attending")


async def test_add_table(db: AsyncSession, user, wedding):
    created = await add_table(db, wedding.id, user.id, name="Table 1", capacity=8, table_type="round")

    assert created["table"]["name"] == "Table 1"
    assert created["table"]["capacity"] == 8
    assert created["table"]["remaining_seats"] == 8


async def test_assign_seat(db: AsyncSession, user, wedding):
    guest = await _create_attending_guest(db, wedding.id, user.id, "Alex", head_count=2)
    table = await add_table(db, wedding.id, user.id, name="Table 2", capacity=6)

    assigned = await assign_seat(db, wedding.id, user.id, guest["id"], table["table"]["id"])

    assert assigned["assignment"]["guest"]["name"] == "Alex"
    assert assigned["assignment"]["table"]["remaining_seats"] == 4


async def test_assign_seat_not_attending(db: AsyncSession, user, wedding):
    guest = await add_guest(db, wedding.id, user.id, name="Pending Guest", side="groom")
    table = await add_table(db, wedding.id, user.id, name="Table 3", capacity=4)

    with pytest.raises(ServiceError, match="Only attending guests can be assigned"):
        await assign_seat(db, wedding.id, user.id, guest["id"], table["table"]["id"])


async def test_assign_seat_over_capacity(db: AsyncSession, user, wedding):
    guest = await _create_attending_guest(db, wedding.id, user.id, "Big Group", head_count=5)
    table = await add_table(db, wedding.id, user.id, name="Small Table", capacity=4)

    with pytest.raises(ServiceError, match="does not have enough remaining capacity"):
        await assign_seat(db, wedding.id, user.id, guest["id"], table["table"]["id"])


async def test_remove_seat(db: AsyncSession, user, wedding):
    guest = await _create_attending_guest(db, wedding.id, user.id, "Removable Guest")
    table = await add_table(db, wedding.id, user.id, name="Table 4", capacity=4)
    assignment = await assign_seat(db, wedding.id, user.id, guest["id"], table["table"]["id"])

    removed = await remove_seat(db, wedding.id, user.id, guest["id"])

    assert removed["deleted"] is True
    assert removed["assignment"]["id"] == assignment["assignment"]["id"]


async def test_get_unseated_guests(db: AsyncSession, user, wedding):
    seated_guest = await _create_attending_guest(db, wedding.id, user.id, "Seated Guest")
    unseated_guest = await _create_attending_guest(db, wedding.id, user.id, "Unseated Guest", head_count=2)
    await add_guest(db, wedding.id, user.id, name="Pending Guest", side="groom")
    table = await add_table(db, wedding.id, user.id, name="Table 5", capacity=4)
    await assign_seat(db, wedding.id, user.id, seated_guest["id"], table["table"]["id"])

    unseated = await get_unseated_guests(db, wedding.id, user.id)

    assert [guest["id"] for guest in unseated["guests"]] == [unseated_guest["id"]]
    assert unseated["summary"] == {"total_unseated_guests": 1, "total_unseated_seats": 2}


async def test_get_seating_chart(db: AsyncSession, user, wedding):
    guest = await _create_attending_guest(db, wedding.id, user.id, "Chart Guest", head_count=2)
    table = await add_table(db, wedding.id, user.id, name="Table 6", capacity=6)
    await assign_seat(db, wedding.id, user.id, guest["id"], table["table"]["id"])

    chart = await get_seating_chart(db, wedding.id, user.id)

    assert chart["summary"] == {"total_seated": 2, "total_attending": 2, "tables_count": 1}
    assert chart["tables"][0]["assigned_guest_count"] == 1
    assert chart["tables"][0]["guests"][0]["guest"]["name"] == "Chart Guest"
