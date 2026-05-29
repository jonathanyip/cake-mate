from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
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
)
from app.services.wedding_service import (
    AuthorizationError,
    check_membership,
    check_write_permission,
    create_wedding,
    get_planning_overview,
    get_wedding,
    get_wedding_context,
    list_weddings,
    update_wedding,
)

pytestmark = pytest.mark.asyncio


async def test_create_wedding(db: AsyncSession, user):
    created = await create_wedding(
        db,
        user.id,
        "Avery",
        "Blake",
        date="2026-09-12",
        total_budget="15000.00",
        location="Napa Valley",
        theme="Modern garden",
    )

    assert created["couple_name_1"] == "Avery"
    assert created["couple_name_2"] == "Blake"
    assert created["date"] == "2026-09-12"
    assert created["total_budget"] == 15000.0
    assert created["member_role"] == "owner"
    assert created["member_count"] == 1
    assert created["modules"] == []

    membership = await db.scalar(
        select(WeddingMember).where(
            WeddingMember.user_id == user.id,
            WeddingMember.wedding_id == created["id"],
        )
    )
    activity = await db.scalar(select(WeddingActivity).where(WeddingActivity.wedding_id == created["id"]))
    assert membership is not None
    assert activity is not None


async def test_list_weddings(db: AsyncSession, user):
    first = await create_wedding(db, user.id, "Avery", "Blake")
    second = await create_wedding(db, user.id, "Chris", "Drew")

    outsider = Wedding(couple_name_1="Other", couple_name_2="Pair")
    db.add(outsider)
    await db.flush()
    db.add(WeddingMember(user_id=user.id + 999, wedding_id=outsider.id, role=WeddingRole.owner))
    await db.commit()

    weddings = await list_weddings(db, user.id)

    assert [item["id"] for item in weddings] == [second["id"], first["id"]]
    assert all(item["member_role"] == "owner" for item in weddings)


async def test_get_wedding(db: AsyncSession, user, wedding: Wedding):
    db.add(
        WeddingModule(
            wedding_id=wedding.id,
            module_name="guests",
            display_order=1,
        )
    )
    await db.commit()

    payload = await get_wedding(db, wedding.id, user.id)

    assert payload["id"] == wedding.id
    assert payload["member_role"] == "owner"
    assert payload["member_count"] == 1
    assert payload["modules"][0]["module_name"] == "guests"


async def test_update_wedding(db: AsyncSession, user, wedding: Wedding):
    updated = await update_wedding(
        db,
        wedding.id,
        user.id,
        location="Beach Resort",
        total_budget="25000.00",
        theme="Coastal",
        status="completed",
    )

    assert updated["location"] == "Beach Resort"
    assert updated["total_budget"] == 25000.0
    assert updated["theme"] == "Coastal"
    assert updated["status"] == "completed"
    assert updated["task_due_dates_recalculated"] == 0


async def test_update_wedding_date_recalculates_tasks(db: AsyncSession, user, wedding: Wedding):
    db.add_all(
        [
            Task(
                wedding_id=wedding.id,
                title="Set budget",
                phase=TaskPhase.month_12,
                due_date=date(2025, 1, 1),
                sort_order=1,
            ),
            Task(
                wedding_id=wedding.id,
                title="Wedding day",
                phase=TaskPhase.wedding_day,
                due_date=date(2025, 1, 2),
                sort_order=1,
            ),
        ]
    )
    await db.commit()

    updated = await update_wedding(db, wedding.id, user.id, date=date(2026, 12, 31))
    tasks = (await db.execute(select(Task).where(Task.wedding_id == wedding.id).order_by(Task.id))).scalars().all()

    assert updated["date"] == "2026-12-31"
    assert updated["task_due_dates_recalculated"] == 2
    assert tasks[0].due_date == date(2025, 12, 31)
    assert tasks[1].due_date == date(2026, 12, 31)


async def test_get_wedding_context(db: AsyncSession, user, wedding: Wedding):
    attending = Guest(
        wedding_id=wedding.id,
        name="Alex Guest",
        side="bride",
        head_count=2,
        invitation_status=InvitationStatus.invited,
        rsvp_status=RSVPStatus.attending,
    )
    pending = Guest(
        wedding_id=wedding.id,
        name="Morgan Guest",
        side="groom",
        head_count=1,
        rsvp_status=RSVPStatus.pending,
    )
    table = SeatingTable(wedding_id=wedding.id, name="Table 1", capacity=8)
    category = BudgetCategory(
        wedding_id=wedding.id,
        name="Venue",
        planned_amount=Decimal("1000.00"),
        display_order=1,
    )
    vendor = Vendor(
        wedding_id=wedding.id,
        name="Venue Co",
        category="venue",
        pipeline_status=PipelineStatus.contacted,
    )
    done_task = Task(
        wedding_id=wedding.id,
        title="Done",
        phase=TaskPhase.month_12,
        status=TaskStatus.done,
        sort_order=1,
    )
    overdue_task = Task(
        wedding_id=wedding.id,
        title="Overdue",
        phase=TaskPhase.month_1,
        due_date=date.today() - timedelta(days=1),
        status=TaskStatus.not_started,
        sort_order=1,
    )
    contribution = Contribution(
        wedding_id=wedding.id,
        person_name="Parent",
        pledged_amount=Decimal("300.00"),
        received_amount=Decimal("150.00"),
    )
    db.add_all([attending, pending, table, category, vendor, done_task, overdue_task, contribution])
    await db.flush()
    db.add(Expense(wedding_id=wedding.id, item_name="Deposit", category_id=category.id, estimated_cost=Decimal("250.00"), actual_cost=Decimal("200.00")))
    db.add(SeatAssignment(guest_id=attending.id, table_id=table.id))
    await db.commit()

    context = await get_wedding_context(db, wedding.id, user.id)

    assert context["wedding"]["member_role"] == "owner"
    assert context["progress"] == {
        "tasks_completed": 1,
        "tasks_total": 2,
        "completion_percentage": 50.0,
        "overdue_tasks": 1,
    }
    assert context["key_stats"]["guests"] == {
        "households": 2,
        "headcount": 3,
        "attending": 2,
        "pending_rsvp": 1,
        "invited": 2,
    }
    assert context["key_stats"]["budget"]["remaining_budget"] == 19800.0
    assert context["key_stats"]["vendors"] == {
        "total": 1,
        "booked": 0,
        "quoted": 0,
        "contacted": 1,
    }


async def test_get_planning_overview(db: AsyncSession, user, wedding: Wedding):
    guest = Guest(
        wedding_id=wedding.id,
        name="Casey Guest",
        side="bride",
        head_count=1,
        rsvp_status=RSVPStatus.attending,
    )
    table = SeatingTable(wedding_id=wedding.id, name="Head Table", capacity=4)
    module = WeddingModule(wedding_id=wedding.id, module_name="seating", display_order=2)
    task = Task(
        wedding_id=wedding.id,
        title="Confirm florist",
        phase=TaskPhase.month_2_3,
        status=TaskStatus.done,
        sort_order=1,
    )
    db.add_all([guest, table, module, task])
    await db.flush()
    db.add(SeatAssignment(guest_id=guest.id, table_id=table.id))
    await db.commit()

    overview = await get_planning_overview(db, wedding.id, user.id)

    assert overview["wedding_id"] == wedding.id
    assert overview["couple"] == "Jamie & Taylor"
    assert overview["modules"]["tasks"]["completed"] == 1
    assert overview["modules"]["guests"]["households"] == 1
    assert overview["modules"]["seating"] == {
        "tables": 1,
        "seated_guests": 1,
        "unseated_guests": 0,
    }
    assert overview["modules"]["enabled"][0]["module_name"] == "seating"


async def test_check_membership_unauthorized(db: AsyncSession, wedding: Wedding):
    intruder = Wedding(couple_name_1="Other", couple_name_2="User")
    db.add(intruder)
    await db.flush()
    stranger = await db.scalar(select(Wedding).where(Wedding.id == intruder.id))
    assert stranger is not None

    with pytest.raises(AuthorizationError, match="is not a member"):
        await check_membership(db, wedding.id, 999)


async def test_check_write_permission_viewer_denied(db: AsyncSession, wedding: Wedding):
    viewer_user = User(
        name="Viewer",
        email="viewer@example.com",
        auth_provider="test",
        auth_id="viewer-1",
    )
    db.add(viewer_user)
    await db.flush()
    db.add(WeddingMember(user_id=viewer_user.id, wedding_id=wedding.id, role=WeddingRole.viewer))
    await db.commit()

    with pytest.raises(AuthorizationError, match="does not have write access"):
        await check_write_permission(db, wedding.id, viewer_user.id)
