from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.models import (
    BudgetCategory,
    Expense,
    Payment,
    User,
    Vendor,
    Wedding,
    WeddingActivity,
    WeddingMember,
    WeddingRole,
)
from app.services.budget_service import (
    add_contribution,
    add_expense,
    create_default_categories,
    get_budget_overview,
    get_contributions,
    get_expenses,
    get_payment_schedule,
    record_payment,
    update_contribution,
    update_expense,
)
from app.services.wedding_service import ServiceError


@pytest_asyncio.fixture()
async def db_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        future=True,
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


async def seed_wedding(db_session, role: WeddingRole = WeddingRole.owner):
    user = User(name="Owner", email="owner@example.com", auth_provider="google", auth_id="1")
    wedding = Wedding(
        couple_name_1="Ava",
        couple_name_2="Noah",
        currency="USD",
        total_budget=Decimal("10000.00"),
    )
    db_session.add_all([user, wedding])
    await db_session.flush()
    db_session.add(
        WeddingMember(user_id=user.id, wedding_id=wedding.id, role=role)
    )
    await db_session.commit()
    return user, wedding


@pytest.mark.asyncio
async def test_get_budget_overview_returns_per_category_breakdown(db_session):
    user, wedding = await seed_wedding(db_session)
    venue = BudgetCategory(
        wedding_id=wedding.id,
        name="Venue & Rentals",
        planned_amount=Decimal("1000.00"),
        display_order=1,
    )
    music = BudgetCategory(
        wedding_id=wedding.id,
        name="Music & Entertainment",
        planned_amount=Decimal("500.00"),
        display_order=2,
    )
    db_session.add_all([venue, music])
    await db_session.flush()

    venue_expense = Expense(
        wedding_id=wedding.id,
        item_name="Venue deposit",
        category_id=venue.id,
        actual_cost=Decimal("900.00"),
    )
    music_expense = Expense(
        wedding_id=wedding.id,
        item_name="Band",
        category_id=music.id,
        actual_cost=Decimal("600.00"),
    )
    db_session.add_all([venue_expense, music_expense])
    await db_session.flush()
    db_session.add(Payment(expense_id=venue_expense.id, amount=Decimal("300.00"), date=date(2025, 1, 1)))
    await db_session.commit()

    overview = await get_budget_overview(db_session, wedding.id, user.id)

    assert overview["total_budget"] == Decimal("10000.00")
    assert overview["totals"] == {
        "planned_amount": Decimal("1500.00"),
        "actual_total": Decimal("1500.00"),
        "paid_total": Decimal("300.00"),
        "balance": Decimal("0.00"),
        "remaining_to_pay": Decimal("1200.00"),
        "budget_remaining": Decimal("8500.00"),
    }
    assert overview["categories"][0]["balance"] == Decimal("100.00")
    assert overview["categories"][1]["is_over_budget"] is True
    assert overview["over_budget_categories"][0]["name"] == "Music & Entertainment"
    assert overview["has_over_budget_categories"] is True


@pytest.mark.asyncio
async def test_expense_lifecycle_and_payment_validation(db_session):
    user, wedding = await seed_wedding(db_session)
    category = BudgetCategory(
        wedding_id=wedding.id,
        name="Photography & Video",
        planned_amount=Decimal("2000.00"),
        display_order=1,
    )
    vendor = Vendor(
        wedding_id=wedding.id,
        name="Evergreen Photos",
        category="Photography",
    )
    db_session.add_all([category, vendor])
    await db_session.commit()

    created = await add_expense(
        db_session,
        wedding.id,
        user.id,
        item_name="Photo package",
        category_id=category.id,
        estimated_cost="600.00",
        due_date=date(2025, 6, 1),
        vendor_id=vendor.id,
        notes="Includes engagement session",
    )
    updated = await update_expense(
        db_session,
        wedding.id,
        user.id,
        created["id"],
        actual_cost="500.00",
        notes="Final invoice received",
    )
    payment = await record_payment(
        db_session,
        wedding.id,
        user.id,
        created["id"],
        amount="200.00",
        date=date(2025, 5, 1),
        method="card",
    )

    assert created["payment_status"] == "unpaid"
    assert updated["actual_cost"] == Decimal("500.00")
    assert payment["remaining_balance"] == Decimal("300.00")
    assert payment["payment_status"] == "partial"

    with pytest.raises(ServiceError, match="cannot exceed remaining balance"):
        await record_payment(
            db_session,
            wedding.id,
            user.id,
            created["id"],
            amount="301.00",
            date=date(2025, 5, 2),
        )

    expenses = await get_expenses(db_session, wedding.id, user.id, category_id=category.id)
    assert expenses == [
        {
            "id": created["id"],
            "wedding_id": wedding.id,
            "item_name": "Photo package",
            "category_id": category.id,
            "category_name": "Photography & Video",
            "estimated_cost": Decimal("600.00"),
            "actual_cost": Decimal("500.00"),
            "due_date": date(2025, 6, 1),
            "vendor_id": vendor.id,
            "vendor_name": "Evergreen Photos",
            "notes": "Final invoice received",
            "amount_paid": Decimal("200.00"),
            "remaining_balance": Decimal("300.00"),
            "payment_status": "partial",
            "created_at": expenses[0]["created_at"],
            "updated_at": expenses[0]["updated_at"],
        }
    ]

    activity_count = await db_session.scalar(select(func.count(WeddingActivity.id)))
    assert activity_count == 3


@pytest.mark.asyncio
async def test_get_payment_schedule_returns_upcoming_unpaid_items_sorted(db_session):
    user, wedding = await seed_wedding(db_session)
    category = BudgetCategory(
        wedding_id=wedding.id,
        name="Catering & Bar",
        planned_amount=Decimal("4000.00"),
        display_order=1,
    )
    db_session.add(category)
    await db_session.flush()

    first = Expense(
        wedding_id=wedding.id,
        item_name="Catering deposit",
        category_id=category.id,
        actual_cost=Decimal("1000.00"),
        due_date=date(2025, 4, 1),
    )
    second = Expense(
        wedding_id=wedding.id,
        item_name="Final catering payment",
        category_id=category.id,
        actual_cost=Decimal("2000.00"),
        due_date=date(2025, 7, 1),
    )
    paid = Expense(
        wedding_id=wedding.id,
        item_name="Cake tasting",
        category_id=category.id,
        actual_cost=Decimal("300.00"),
        due_date=date(2025, 3, 1),
    )
    db_session.add_all([first, second, paid])
    await db_session.flush()
    db_session.add_all(
        [
            Payment(expense_id=first.id, amount=Decimal("250.00"), date=date(2025, 2, 1)),
            Payment(expense_id=paid.id, amount=Decimal("300.00"), date=date(2025, 2, 15)),
        ]
    )
    await db_session.commit()

    schedule = await get_payment_schedule(db_session, wedding.id, user.id)

    assert [item["item_name"] for item in schedule] == [
        "Catering deposit",
        "Final catering payment",
    ]
    assert schedule[0]["remaining_balance"] == Decimal("750.00")
    assert schedule[1]["payment_status"] == "unpaid"


@pytest.mark.asyncio
async def test_contributions_and_default_categories(db_session):
    user, wedding = await seed_wedding(db_session)

    categories = await create_default_categories(db_session, wedding.id)
    categories_again = await create_default_categories(db_session, wedding.id)
    created = await add_contribution(
        db_session,
        wedding.id,
        user.id,
        person_name="Grace",
        pledged_amount="1500.00",
        received_amount="500.00",
        relationship="Parent",
        notes="Will transfer the rest next month",
    )
    updated = await update_contribution(
        db_session,
        wedding.id,
        user.id,
        created["id"],
        received_amount="1500.00",
    )
    contributions = await get_contributions(db_session, wedding.id, user.id)

    assert len(categories) == 10
    assert len(categories_again) == 10
    assert categories[0]["name"] == "Venue & Rentals"
    assert updated["is_fully_received"] is True
    assert contributions["totals"] == {
        "pledged_amount": Decimal("1500.00"),
        "received_amount": Decimal("1500.00"),
        "remaining_amount": Decimal("0.00"),
    }
    assert contributions["contributions"][0]["person_name"] == "Grace"
