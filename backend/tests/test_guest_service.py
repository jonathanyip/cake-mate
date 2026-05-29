from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import DietaryOption, Guest, MealOption, RSVPStatus
from app.services.guest_service import (
    add_guest,
    add_guests_bulk,
    get_dietary_options,
    get_guest_list,
    get_guest_summary,
    get_meal_options,
    remove_guest,
    set_dietary_options,
    set_meal_options,
    update_guest,
)
from app.services.wedding_service import ServiceError

pytestmark = pytest.mark.asyncio


async def test_add_guest(db: AsyncSession, user, wedding):
    created = await add_guest(
        db,
        wedding.id,
        user.id,
        name="Alex Johnson",
        side="bride",
        head_count=2,
        email="alex@example.com",
    )

    assert created["name"] == "Alex Johnson"
    assert created["side"] == "bride"
    assert created["head_count"] == 2
    assert created["invitation_status"] == "not_sent"
    assert created["rsvp_status"] == "pending"


async def test_add_guests_bulk(db: AsyncSession, user, wedding):
    meal_options = await set_meal_options(
        db,
        wedding.id,
        user.id,
        [{"name": "Chicken", "description": "Herb roasted", "cost_per_person": "25.00"}],
    )
    dietary_options = await set_dietary_options(
        db,
        wedding.id,
        user.id,
        [{"name": "Vegetarian"}],
    )

    created = await add_guests_bulk(
        db,
        wedding.id,
        user.id,
        [
            {
                "name": "Pat Lee",
                "side": "bride",
                "rsvp_status": "attending",
                "meal_choice": meal_options[0]["name"],
                "dietary_restrictions": [dietary_options[0]["id"], "Nut allergy"],
                "invitation_status": "save_the_date_sent",
            },
            {
                "name": "Sam Kim",
                "side": "groom",
                "head_count": 2,
            },
        ],
    )

    assert [guest["name"] for guest in created] == ["Pat Lee", "Sam Kim"]
    assert created[0]["meal_choice"]["name"] == "Chicken"
    assert len(created[0]["dietary_restrictions"]) == 2
    assert created[1]["head_count"] == 2


async def test_get_guest_list(db: AsyncSession, user, wedding):
    await add_guest(db, wedding.id, user.id, name="First Guest", side="bride")
    await add_guest(db, wedding.id, user.id, name="Second Guest", side="groom")

    guests = await get_guest_list(db, wedding.id, user.id)

    assert [guest["name"] for guest in guests] == ["First Guest", "Second Guest"]


async def test_get_guest_list_filtered(db: AsyncSession, user, wedding):
    meal_options = await set_meal_options(db, wedding.id, user.id, [{"name": "Fish"}])
    dietary_options = await set_dietary_options(db, wedding.id, user.id, [{"name": "Gluten Free"}])
    created = await add_guests_bulk(
        db,
        wedding.id,
        user.id,
        [
            {
                "name": "Fish Guest",
                "side": "bride",
                "rsvp_status": "attending",
                "meal_choice_id": meal_options[0]["id"],
                "dietary_restrictions": [dietary_options[0]["id"]],
            },
            {
                "name": "Pending Guest",
                "side": "groom",
            },
        ],
    )

    by_side = await get_guest_list(db, wedding.id, user.id, {"side": "bride"})
    by_meal = await get_guest_list(db, wedding.id, user.id, {"meal_choice": "Fish"})
    with_dietary = await get_guest_list(db, wedding.id, user.id, {"has_dietary": True})

    assert [guest["id"] for guest in by_side] == [created[0]["id"]]
    assert [guest["id"] for guest in by_meal] == [created[0]["id"]]
    assert [guest["id"] for guest in with_dietary] == [created[0]["id"]]


async def test_update_guest(db: AsyncSession, user, wedding):
    guest = await add_guest(db, wedding.id, user.id, name="Taylor Guest", side="bride")
    meal_options = await set_meal_options(db, wedding.id, user.id, [{"name": "Steak"}])
    dietary_options = await set_dietary_options(db, wedding.id, user.id, [{"name": "Vegan"}])

    updated = await update_guest(
        db,
        wedding.id,
        guest["id"],
        user.id,
        invitation_status="save_the_date_sent",
        rsvp_status="attending",
        meal_choice_id=meal_options[0]["id"],
        dietary_restrictions=[dietary_options[0]["id"]],
        notes="Seated with cousins",
    )

    assert updated["invitation_status"] == "save_the_date_sent"
    assert updated["rsvp_status"] == "attending"
    assert updated["meal_choice"]["name"] == "Steak"
    assert updated["dietary_restrictions"][0]["dietary_option"]["name"] == "Vegan"
    assert updated["notes"] == "Seated with cousins"


async def test_update_guest_invalid_transition(db: AsyncSession, user, wedding):
    guest = await add_guest(db, wedding.id, user.id, name="Jordan Guest", side="groom")
    meal_options = await set_meal_options(db, wedding.id, user.id, [{"name": "Pasta"}])

    with pytest.raises(ServiceError, match="Cannot set meal choice unless RSVP is attending"):
        await update_guest(
            db,
            wedding.id,
            guest["id"],
            user.id,
            meal_choice_id=meal_options[0]["id"],
        )


async def test_remove_guest_soft_delete(db: AsyncSession, user, wedding):
    guest = await add_guest(db, wedding.id, user.id, name="Remove Me", side="bride")

    removed = await remove_guest(db, wedding.id, guest["id"], user.id)
    remaining = await get_guest_list(db, wedding.id, user.id)
    stored = await db.scalar(select(Guest).where(Guest.id == guest["id"]))

    assert removed["id"] == guest["id"]
    assert removed["deleted_at"] is not None
    assert remaining == []
    assert stored.deleted_at is not None


async def test_get_guest_summary_rsvp(db: AsyncSession, user, wedding):
    await add_guests_bulk(
        db,
        wedding.id,
        user.id,
        [
            {"name": "Attend", "side": "bride", "head_count": 2, "rsvp_status": "attending"},
            {"name": "Decline", "side": "groom", "rsvp_status": "declined"},
            {"name": "Pending", "side": "groom", "head_count": 3},
        ],
    )

    summary = await get_guest_summary(db, wedding.id, user.id, "rsvp")

    assert summary == {
        "pending": 1,
        "attending": 1,
        "declined": 1,
        "not_sure": 0,
        "total_head_count": 6,
    }


async def test_get_guest_summary_meals(db: AsyncSession, user, wedding):
    meal_options = await set_meal_options(
        db,
        wedding.id,
        user.id,
        [{"name": "Chicken"}, {"name": "Fish"}],
    )
    await add_guests_bulk(
        db,
        wedding.id,
        user.id,
        [
            {"name": "Guest 1", "side": "bride", "rsvp_status": "attending", "meal_choice_id": meal_options[0]["id"]},
            {"name": "Guest 2", "side": "groom", "rsvp_status": "attending", "meal_choice_id": meal_options[1]["id"]},
            {"name": "Guest 3", "side": "groom"},
        ],
    )

    summary = await get_guest_summary(db, wedding.id, user.id, "meals")

    assert summary == {"choices": {"Chicken": 1, "Fish": 1}, "without_choice": 1}


async def test_meal_options_crud(db: AsyncSession, user, wedding):
    created = await set_meal_options(
        db,
        wedding.id,
        user.id,
        [{"name": "Chicken", "description": "Roasted", "cost_per_person": "20.50"}],
    )
    updated = await set_meal_options(
        db,
        wedding.id,
        user.id,
        [
            {"id": created[0]["id"], "name": "Chicken Supreme", "cost_per_person": "22.00"},
            {"name": "Vegetarian", "description": "Seasonal"},
        ],
    )
    options = await get_meal_options(db, wedding.id, user.id)

    assert created[0]["name"] == "Chicken"
    assert updated[0]["name"] == "Chicken Supreme"
    assert updated[0]["cost_per_person"] == 22.0
    assert [option["name"] for option in options] == ["Chicken Supreme", "Vegetarian"]


async def test_dietary_options_crud(db: AsyncSession, user, wedding):
    created = await set_dietary_options(db, wedding.id, user.id, [{"name": "Vegan"}])
    updated = await set_dietary_options(
        db,
        wedding.id,
        user.id,
        [
            {"id": created[0]["id"], "name": "Vegetarian"},
            {"name": "Nut Free"},
        ],
    )
    options = await get_dietary_options(db, wedding.id, user.id)

    assert created[0]["name"] == "Vegan"
    assert updated[0]["name"] == "Vegetarian"
    assert [option["name"] for option in options] == ["Vegetarian", "Nut Free"]
