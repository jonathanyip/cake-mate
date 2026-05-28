from __future__ import annotations

from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.models import (
    BudgetCategory,
    Expense,
    PipelineStatus,
    User,
    Vendor,
    Wedding,
    WeddingActivity,
    WeddingMember,
    WeddingRole,
)
from app.services.vendor_service import (
    ServiceError,
    add_vendor,
    book_vendor,
    get_vendor_pipeline,
    remove_vendor,
    update_vendor,
)


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        user = User(
            name="Alex",
            email="alex@example.com",
            auth_provider="google",
            auth_id="alex-auth-id",
        )
        wedding = Wedding(couple_name_1="Alex", couple_name_2="Sam")
        session.add_all([user, wedding])
        await session.flush()
        member = WeddingMember(user_id=user.id, wedding_id=wedding.id, role=WeddingRole.owner)
        session.add(member)
        await session.commit()
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_add_vendor_and_group_pipeline_excludes_soft_deleted(db_session: AsyncSession):
    created = await add_vendor(
        db_session,
        wedding_id=1,
        user_id=1,
        name="Bloom Florals",
        category="florist",
        rating=5,
    )
    assert created["pipeline_status"] == "researching"

    result = await db_session.execute(select(Vendor).where(Vendor.id == created["id"]))
    vendor = result.scalar_one()
    vendor.pipeline_status = PipelineStatus.contacted
    deleted_vendor = Vendor(
        wedding_id=1,
        name="Old Florals",
        category="florist",
        pipeline_status=PipelineStatus.quoted,
    )
    db_session.add(deleted_vendor)
    await db_session.flush()
    deleted_vendor.deleted_at = vendor.created_at
    await db_session.commit()

    pipeline = await get_vendor_pipeline(db_session, wedding_id=1, user_id=1, category="florist")
    assert [vendor["name"] for vendor in pipeline["contacted"]] == ["Bloom Florals"]
    assert pipeline["quoted"] == []

    activity_result = await db_session.execute(select(WeddingActivity))
    assert activity_result.scalars().all()


@pytest.mark.asyncio
async def test_update_vendor_rejects_invalid_pipeline_skip(db_session: AsyncSession):
    vendor = Vendor(wedding_id=1, name="Studio Lens", category="photography")
    db_session.add(vendor)
    await db_session.commit()

    with pytest.raises(ServiceError, match="Invalid pipeline transition"):
        await update_vendor(
            db_session,
            wedding_id=1,
            user_id=1,
            vendor_id=vendor.id,
            pipeline_status="booked",
        )


@pytest.mark.asyncio
async def test_book_vendor_requires_quote_and_creates_budget_expense(db_session: AsyncSession):
    vendor = Vendor(
        wedding_id=1,
        name="Golden Hall",
        category="venue",
        pipeline_status=PipelineStatus.quoted,
        estimated_cost=Decimal("12000.00"),
    )
    db_session.add(vendor)
    await db_session.commit()

    booked = await book_vendor(db_session, wedding_id=1, user_id=1, vendor_id=vendor.id)

    assert booked["pipeline_status"] == "booked"
    assert booked["expense_created"] is True
    assert booked["budget_expense"]["item_name"] == "Golden Hall"
    assert booked["budget_category"]["name"] == "venue"

    expense_result = await db_session.execute(select(Expense).where(Expense.vendor_id == vendor.id))
    expense = expense_result.scalar_one()
    assert str(expense.estimated_cost) == "12000.00"
    assert booked["budget_expense"]["estimated_cost"] == "12000.00"

    category_result = await db_session.execute(select(BudgetCategory).where(BudgetCategory.name == "venue"))
    assert category_result.scalar_one()


@pytest.mark.asyncio
async def test_remove_vendor_soft_deletes_record(db_session: AsyncSession):
    vendor = Vendor(wedding_id=1, name="Cake Dreams", category="cake")
    db_session.add(vendor)
    await db_session.commit()

    removed = await remove_vendor(db_session, wedding_id=1, vendor_id=vendor.id, user_id=1)

    assert removed["deleted_at"] is not None
    with pytest.raises(ServiceError, match="Vendor not found"):
        await update_vendor(
            db_session,
            wedding_id=1,
            user_id=1,
            vendor_id=vendor.id,
            notes="Should fail for deleted vendor",
        )
