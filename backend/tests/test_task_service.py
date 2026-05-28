import os
from datetime import date, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from app.database import Base
from app.models.models import Task, TaskDependency, TaskPhase, TaskStatus, User, Wedding, WeddingMember, WeddingRole
from app.services.task_service import (
    add_task,
    apply_checklist_template,
    get_checklist,
    get_overdue_tasks,
    get_upcoming_tasks,
    remove_task,
    update_task_status,
)
from app.services.wedding_service import ServiceError


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        future=True,
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


async def seed_wedding(db_session: AsyncSession) -> tuple[User, Wedding, WeddingMember]:
    user = User(name="Jordan", email="jordan@example.com", auth_provider="google", auth_id="abc123")
    wedding = Wedding(couple_name_1="Alex", couple_name_2="Sam")
    db_session.add_all([user, wedding])
    await db_session.flush()

    member = WeddingMember(user_id=user.id, wedding_id=wedding.id, role=WeddingRole.owner)
    db_session.add(member)
    await db_session.commit()
    await db_session.refresh(user)
    await db_session.refresh(wedding)
    await db_session.refresh(member)
    return user, wedding, member


@pytest.mark.asyncio
async def test_apply_checklist_template_creates_default_tasks(db_session: AsyncSession) -> None:
    user, wedding, _member = await seed_wedding(db_session)

    result = await apply_checklist_template(
        db_session,
        wedding.id,
        user.id,
        wedding_date=date(2026, 6, 20),
    )

    assert result["created_count"] == 40

    total_tasks = await db_session.scalar(select(func.count(Task.id)))
    total_dependencies = await db_session.scalar(select(func.count(TaskDependency.id)))
    wedding_day_tasks = await db_session.scalar(
        select(func.count(Task.id)).where(Task.phase == TaskPhase.wedding_day)
    )

    assert total_tasks == 40
    assert total_dependencies == 32
    assert wedding_day_tasks == 5
    assert all(task["is_template_task"] for task in result["tasks"])
    assert all(task["due_date"] for task in result["tasks"])


@pytest.mark.asyncio
async def test_update_task_status_enforces_dependency_rules(db_session: AsyncSession) -> None:
    user, wedding, _member = await seed_wedding(db_session)

    prerequisite = await add_task(db_session, wedding.id, user.id, "Set budget", TaskPhase.month_12)
    dependent = await add_task(db_session, wedding.id, user.id, "Book venue", TaskPhase.month_10_11)
    db_session.add(
        TaskDependency(task_id=dependent["id"], depends_on_task_id=prerequisite["id"])
    )
    await db_session.commit()

    with pytest.raises(ServiceError):
        await update_task_status(
            db_session, wedding.id, user.id, dependent["id"], TaskStatus.done
        )

    await update_task_status(
        db_session, wedding.id, user.id, prerequisite["id"], TaskStatus.done
    )

    with pytest.raises(ServiceError):
        await update_task_status(
            db_session, wedding.id, user.id, dependent["id"], TaskStatus.done
        )

    await update_task_status(
        db_session, wedding.id, user.id, dependent["id"], TaskStatus.in_progress
    )
    updated = await update_task_status(
        db_session, wedding.id, user.id, dependent["id"], TaskStatus.done
    )

    assert updated["status"] == TaskStatus.done.value


@pytest.mark.asyncio
async def test_task_queries_ignore_soft_deleted_items(db_session: AsyncSession) -> None:
    user, wedding, _member = await seed_wedding(db_session)
    today = date.today()

    overdue = await add_task(
        db_session,
        wedding.id,
        user.id,
        "Pay deposit",
        TaskPhase.month_4_5,
        due_date=today - timedelta(days=2),
    )
    upcoming = await add_task(
        db_session,
        wedding.id,
        user.id,
        "Confirm florist",
        TaskPhase.month_2_3,
        due_date=today + timedelta(days=3),
    )
    removed = await add_task(
        db_session,
        wedding.id,
        user.id,
        "Old task",
        TaskPhase.month_1,
        due_date=today + timedelta(days=1),
    )

    await remove_task(db_session, wedding.id, user.id, removed["id"])

    checklist = await get_checklist(db_session, wedding.id, user.id)
    checklist_ids = {task["id"] for phase in checklist for task in phase["tasks"]}
    upcoming_ids = {task["id"] for task in await get_upcoming_tasks(db_session, wedding.id, user.id)}
    overdue_ids = {task["id"] for task in await get_overdue_tasks(db_session, wedding.id, user.id)}

    assert removed["id"] not in checklist_ids
    assert upcoming["id"] in upcoming_ids
    assert removed["id"] not in upcoming_ids
    assert overdue["id"] in overdue_ids
