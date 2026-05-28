"""Checklist and task domain service for CakeMate."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.models import Task, TaskDependency, TaskPhase, TaskStatus, WeddingActivity, WeddingMember, WeddingRole
from app.services.wedding_service import ServiceError, check_membership, check_write_permission

PHASE_ORDER: tuple[TaskPhase, ...] = (
    TaskPhase.month_12,
    TaskPhase.month_10_11,
    TaskPhase.month_8_9,
    TaskPhase.month_6_7,
    TaskPhase.month_4_5,
    TaskPhase.month_2_3,
    TaskPhase.month_1,
    TaskPhase.wedding_day,
)

PHASE_MONTHS_BEFORE: dict[TaskPhase, int] = {
    TaskPhase.month_12: 12,
    TaskPhase.month_10_11: 10,
    TaskPhase.month_8_9: 8,
    TaskPhase.month_6_7: 6,
    TaskPhase.month_4_5: 4,
    TaskPhase.month_2_3: 2,
    TaskPhase.month_1: 1,
    TaskPhase.wedding_day: 0,
}

VALID_STATUS_TRANSITIONS: set[tuple[TaskStatus, TaskStatus]] = {
    (TaskStatus.not_started, TaskStatus.in_progress),
    (TaskStatus.in_progress, TaskStatus.done),
    (TaskStatus.in_progress, TaskStatus.skipped),
    (TaskStatus.skipped, TaskStatus.in_progress),
}

UPDATABLE_FIELDS = {"title", "description", "due_date", "assigned_to", "category"}


@dataclass(frozen=True)
class TemplateTaskBlueprint:
    key: str
    title: str
    phase: TaskPhase
    category: str
    description: str | None = None
    depends_on: list[str] = field(default_factory=list)


TEMPLATE_TASKS: tuple[TemplateTaskBlueprint, ...] = (
    TemplateTaskBlueprint("budget", "Set budget", TaskPhase.month_12, "planning"),
    TemplateTaskBlueprint("guest-draft", "Draft guest list", TaskPhase.month_12, "guests", depends_on=["budget"]),
    TemplateTaskBlueprint("hire-planner", "Hire planner", TaskPhase.month_12, "vendors", depends_on=["guest-draft"]),
    TemplateTaskBlueprint("venue-tours", "Book venue tours", TaskPhase.month_12, "venue", depends_on=["hire-planner"]),
    TemplateTaskBlueprint("vision", "Set wedding vision", TaskPhase.month_12, "design", depends_on=["venue-tours"]),
    TemplateTaskBlueprint("choose-date", "Choose date", TaskPhase.month_10_11, "planning"),
    TemplateTaskBlueprint("book-venue", "Book venue", TaskPhase.month_10_11, "venue", depends_on=["choose-date"]),
    TemplateTaskBlueprint("research-photographers", "Research photographers", TaskPhase.month_10_11, "vendors", depends_on=["book-venue"]),
    TemplateTaskBlueprint("create-website", "Create wedding website", TaskPhase.month_10_11, "guests", depends_on=["research-photographers"]),
    TemplateTaskBlueprint("decide-party", "Decide wedding party", TaskPhase.month_10_11, "planning", depends_on=["create-website"]),
    TemplateTaskBlueprint("finalize-guest-list", "Finalize guest list", TaskPhase.month_8_9, "guests"),
    TemplateTaskBlueprint("order-attire", "Order wedding attire", TaskPhase.month_8_9, "attire", depends_on=["finalize-guest-list"]),
    TemplateTaskBlueprint("book-florist", "Book florist", TaskPhase.month_8_9, "vendors", depends_on=["order-attire"]),
    TemplateTaskBlueprint("save-the-dates", "Send save-the-dates", TaskPhase.month_8_9, "stationery", depends_on=["book-florist"]),
    TemplateTaskBlueprint("engagement-photos", "Schedule engagement photos", TaskPhase.month_8_9, "photos", depends_on=["save-the-dates"]),
    TemplateTaskBlueprint("book-transport", "Book transport", TaskPhase.month_6_7, "logistics"),
    TemplateTaskBlueprint("plan-honeymoon", "Plan honeymoon", TaskPhase.month_6_7, "travel", depends_on=["book-transport"]),
    TemplateTaskBlueprint("schedule-tastings", "Schedule tastings", TaskPhase.month_6_7, "catering", depends_on=["plan-honeymoon"]),
    TemplateTaskBlueprint("finalize-theme", "Finalize theme", TaskPhase.month_6_7, "design", depends_on=["schedule-tastings"]),
    TemplateTaskBlueprint("order-party-attire", "Order wedding party attire", TaskPhase.month_6_7, "attire", depends_on=["finalize-theme"]),
    TemplateTaskBlueprint("confirm-vendors", "Confirm key vendors", TaskPhase.month_4_5, "vendors"),
    TemplateTaskBlueprint("book-hair-makeup", "Book hair and makeup", TaskPhase.month_4_5, "beauty", depends_on=["confirm-vendors"]),
    TemplateTaskBlueprint("start-invitations", "Start invitations", TaskPhase.month_4_5, "stationery", depends_on=["book-hair-makeup"]),
    TemplateTaskBlueprint("plan-ceremony", "Plan ceremony", TaskPhase.month_4_5, "ceremony", depends_on=["start-invitations"]),
    TemplateTaskBlueprint("license-research", "Research marriage license requirements", TaskPhase.month_4_5, "legal", depends_on=["plan-ceremony"]),
    TemplateTaskBlueprint("send-invitations", "Send invitations", TaskPhase.month_2_3, "stationery"),
    TemplateTaskBlueprint("final-fitting", "Attend final fitting", TaskPhase.month_2_3, "attire", depends_on=["send-invitations"]),
    TemplateTaskBlueprint("day-schedule", "Create wedding day schedule", TaskPhase.month_2_3, "logistics", depends_on=["final-fitting"]),
    TemplateTaskBlueprint("buy-rings", "Buy wedding rings", TaskPhase.month_2_3, "jewelry", depends_on=["day-schedule"]),
    TemplateTaskBlueprint("write-vows", "Write vows", TaskPhase.month_2_3, "ceremony", depends_on=["buy-rings"]),
    TemplateTaskBlueprint("apply-license", "Apply for marriage license", TaskPhase.month_1, "legal"),
    TemplateTaskBlueprint("final-headcount", "Confirm final headcount", TaskPhase.month_1, "guests", depends_on=["apply-license"]),
    TemplateTaskBlueprint("confirm-payments", "Confirm final vendor payments", TaskPhase.month_1, "budget", depends_on=["final-headcount"]),
    TemplateTaskBlueprint("pack-honeymoon", "Pack for honeymoon", TaskPhase.month_1, "travel", depends_on=["confirm-payments"]),
    TemplateTaskBlueprint("wedding-parties", "Attend wedding parties", TaskPhase.month_1, "events", depends_on=["pack-honeymoon"]),
    TemplateTaskBlueprint("walkthrough", "Do final venue walkthrough", TaskPhase.wedding_day, "venue"),
    TemplateTaskBlueprint("emergency-kit", "Prepare emergency kit", TaskPhase.wedding_day, "logistics", depends_on=["walkthrough"]),
    TemplateTaskBlueprint("handoff", "Hand off plans to coordinator", TaskPhase.wedding_day, "coordination", depends_on=["emergency-kit"]),
    TemplateTaskBlueprint("timeline-check", "Check getting-ready timeline", TaskPhase.wedding_day, "logistics", depends_on=["handoff"]),
    TemplateTaskBlueprint("say-i-do", 'Say "I do"', TaskPhase.wedding_day, "ceremony", depends_on=["timeline-check"]),
)


def _serialize_scalar(value: Any) -> Any:
    if isinstance(value, (TaskPhase, TaskStatus, WeddingRole)):
        return value.value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _serialize_task(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "wedding_id": task.wedding_id,
        "title": task.title,
        "description": task.description,
        "phase": task.phase.value,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "status": task.status.value,
        "assigned_to": task.assigned_to,
        "category": task.category,
        "is_template_task": task.is_template_task,
        "sort_order": task.sort_order,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


def _serialize_changes(changes: dict[str, Any]) -> dict[str, Any]:
    return {key: _serialize_scalar(value) for key, value in changes.items()}


def _coerce_phase(phase: TaskPhase | str) -> TaskPhase:
    if isinstance(phase, TaskPhase):
        return phase
    try:
        return TaskPhase(phase)
    except ValueError as exc:
        raise ServiceError(f"Invalid task phase: {phase}", status_code=400) from exc


def _coerce_status(status: TaskStatus | str) -> TaskStatus:
    if isinstance(status, TaskStatus):
        return status
    try:
        return TaskStatus(status)
    except ValueError as exc:
        raise ServiceError(f"Invalid task status: {status}", status_code=400) from exc


def _coerce_date(value: date | str | None, field_name: str) -> date | None:
    if value is None or isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ServiceError(f"Invalid {field_name}: {value}", status_code=400) from exc


def _subtract_months(source_date: date, months: int) -> date:
    month_index = source_date.month - 1 - months
    year = source_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(source_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _calculate_due_date(phase: TaskPhase, wedding_date: date, sort_order: int) -> date:
    months_before = PHASE_MONTHS_BEFORE[phase]
    if months_before == 0:
        return wedding_date
    anchor_date = _subtract_months(wedding_date, months_before)
    return anchor_date + timedelta(days=max(sort_order - 1, 0) * 7)


async def _log_activity(
    db: AsyncSession,
    *,
    wedding_id: int,
    user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any] | None = None,
) -> None:
    db.add(
        WeddingActivity(
            wedding_id=wedding_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=_serialize_changes(changes or {}),
        )
    )


async def _resolve_activity_user_id(db: AsyncSession, wedding_id: int) -> int:
    result = await db.execute(
        select(WeddingMember.user_id)
        .where(WeddingMember.wedding_id == wedding_id)
        .order_by(WeddingMember.id)
        .limit(1)
    )
    user_id = result.scalar_one_or_none()
    if user_id is None:
        raise ServiceError("Wedding has no members to attribute activity to", status_code=400)
    return user_id


async def _get_task_or_error(db: AsyncSession, wedding_id: int, task_id: int) -> Task:
    result = await db.execute(
        select(Task).where(
            Task.id == task_id,
            Task.wedding_id == wedding_id,
            Task.deleted_at.is_(None),
        )
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise ServiceError("Task not found", status_code=404)
    return task


async def _validate_assigned_to(
    db: AsyncSession, wedding_id: int, assigned_to: int | None
) -> int | None:
    if assigned_to is None:
        return None
    result = await db.execute(
        select(WeddingMember.id).where(
            WeddingMember.id == assigned_to,
            WeddingMember.wedding_id == wedding_id,
        )
    )
    member_id = result.scalar_one_or_none()
    if member_id is None:
        raise ServiceError("Assigned wedding member was not found", status_code=400)
    return member_id


async def _get_dependency_statuses(
    db: AsyncSession, wedding_id: int, task_id: int
) -> list[Task]:
    dependency_task = aliased(Task)
    result = await db.execute(
        select(dependency_task)
        .join(TaskDependency, TaskDependency.depends_on_task_id == dependency_task.id)
        .where(
            TaskDependency.task_id == task_id,
            dependency_task.wedding_id == wedding_id,
            dependency_task.deleted_at.is_(None),
        )
        .order_by(dependency_task.id)
    )
    return list(result.scalars().all())


async def _next_sort_order(db: AsyncSession, wedding_id: int, phase: TaskPhase) -> int:
    result = await db.execute(
        select(func.max(Task.sort_order)).where(
            Task.wedding_id == wedding_id,
            Task.phase == phase,
            Task.deleted_at.is_(None),
        )
    )
    max_sort_order = result.scalar_one_or_none()
    return (max_sort_order or 0) + 1


async def get_checklist(
    db: AsyncSession, wedding_id: int, user_id: int, phase: TaskPhase | str | None = None
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)
    phase_filter = _coerce_phase(phase) if phase is not None else None

    query = (
        select(Task)
        .where(Task.wedding_id == wedding_id, Task.deleted_at.is_(None))
        .order_by(Task.phase, Task.sort_order, Task.due_date, Task.id)
    )
    if phase_filter is not None:
        query = query.where(Task.phase == phase_filter)

    result = await db.execute(query)
    tasks = list(result.scalars().all())

    phase_groups: list[dict[str, Any]] = []
    for ordered_phase in PHASE_ORDER:
        if phase_filter is not None and ordered_phase != phase_filter:
            continue
        phase_tasks = [task for task in tasks if task.phase == ordered_phase]
        if phase_filter is None and not phase_tasks:
            continue
        phase_groups.append(
            {
                "phase": ordered_phase.value,
                "completed_tasks": sum(task.status == TaskStatus.done for task in phase_tasks),
                "total_tasks": len(phase_tasks),
                "tasks": [_serialize_task(task) for task in phase_tasks],
            }
        )

    return phase_groups


async def update_task_status(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    task_id: int,
    status: TaskStatus | str,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    task = await _get_task_or_error(db, wedding_id, task_id)
    new_status = _coerce_status(status)

    if task.status == new_status:
        raise ServiceError("Task is already in that status", status_code=400)

    dependencies = await _get_dependency_statuses(db, wedding_id, task.id)
    if new_status == TaskStatus.done:
        if dependencies and any(dependency.status != TaskStatus.done for dependency in dependencies):
            raise ServiceError("Task dependencies must be completed before marking this task done", status_code=400)
        if task.status == TaskStatus.not_started and dependencies:
            raise ServiceError(
                "A task with dependencies cannot move directly from not_started to done",
                status_code=400,
            )

    if task.status == TaskStatus.not_started and new_status == TaskStatus.done and not dependencies:
        pass
    elif (task.status, new_status) not in VALID_STATUS_TRANSITIONS:
        raise ServiceError(
            f"Invalid task status transition: {task.status.value} -> {new_status.value}",
            status_code=400,
        )

    previous_status = task.status
    task.status = new_status
    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="update_task_status",
        entity_type="task",
        entity_id=task.id,
        changes={"from_status": previous_status, "to_status": new_status},
    )
    await db.commit()
    await db.refresh(task)
    return _serialize_task(task)


async def add_task(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    title: str,
    phase: TaskPhase | str,
    due_date: date | str | None = None,
    description: str | None = None,
    assigned_to: int | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    phase_value = _coerce_phase(phase)
    due_date_value = _coerce_date(due_date, "due_date")
    assigned_member_id = await _validate_assigned_to(db, wedding_id, assigned_to)

    task = Task(
        wedding_id=wedding_id,
        title=title,
        description=description,
        phase=phase_value,
        due_date=due_date_value,
        assigned_to=assigned_member_id,
        category=category,
        is_template_task=False,
        sort_order=await _next_sort_order(db, wedding_id, phase_value),
    )
    db.add(task)
    await db.flush()
    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="add_task",
        entity_type="task",
        entity_id=task.id,
        changes={
            "title": task.title,
            "phase": task.phase,
            "due_date": task.due_date,
            "assigned_to": task.assigned_to,
            "category": task.category,
        },
    )
    await db.commit()
    await db.refresh(task)
    return _serialize_task(task)


async def update_task(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    task_id: int,
    **fields: Any,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    task = await _get_task_or_error(db, wedding_id, task_id)

    if "status" in fields:
        raise ServiceError("Use update_task_status to change task status", status_code=400)

    invalid_fields = sorted(set(fields) - UPDATABLE_FIELDS)
    if invalid_fields:
        raise ServiceError(
            f"Unsupported task fields: {', '.join(invalid_fields)}",
            status_code=400,
        )
    if not fields:
        raise ServiceError("No task fields were provided", status_code=400)

    changes: dict[str, Any] = {}
    for field_name, field_value in fields.items():
        if field_name == "due_date":
            field_value = _coerce_date(field_value, "due_date")
        elif field_name == "assigned_to":
            field_value = await _validate_assigned_to(db, wedding_id, field_value)

        if getattr(task, field_name) != field_value:
            changes[f"old_{field_name}"] = getattr(task, field_name)
            changes[f"new_{field_name}"] = field_value
            setattr(task, field_name, field_value)

    if not changes:
        return _serialize_task(task)

    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="update_task",
        entity_type="task",
        entity_id=task.id,
        changes=changes,
    )
    await db.commit()
    await db.refresh(task)
    return _serialize_task(task)


async def remove_task(
    db: AsyncSession, wedding_id: int, user_id: int, task_id: int
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    task = await _get_task_or_error(db, wedding_id, task_id)
    task.deleted_at = datetime.now(UTC).replace(tzinfo=None)

    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="remove_task",
        entity_type="task",
        entity_id=task.id,
        changes={"deleted_at": task.deleted_at},
    )
    await db.commit()
    return {"id": task_id, "deleted": True}


async def get_upcoming_tasks(
    db: AsyncSession, wedding_id: int, user_id: int, days: int = 7
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)
    if days < 0:
        raise ServiceError("days must be non-negative", status_code=400)

    today = date.today()
    end_date = today + timedelta(days=days)
    result = await db.execute(
        select(Task)
        .where(
            Task.wedding_id == wedding_id,
            Task.deleted_at.is_(None),
            Task.due_date.is_not(None),
            Task.due_date >= today,
            Task.due_date <= end_date,
            Task.status.notin_([TaskStatus.done, TaskStatus.skipped]),
        )
        .order_by(Task.due_date, Task.phase, Task.sort_order, Task.id)
    )
    return [_serialize_task(task) for task in result.scalars().all()]


async def get_overdue_tasks(
    db: AsyncSession, wedding_id: int, user_id: int
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)
    today = date.today()
    result = await db.execute(
        select(Task)
        .where(
            Task.wedding_id == wedding_id,
            Task.deleted_at.is_(None),
            Task.due_date.is_not(None),
            Task.due_date < today,
            Task.status.notin_([TaskStatus.done, TaskStatus.skipped]),
        )
        .order_by(Task.due_date, Task.phase, Task.sort_order, Task.id)
    )
    return [_serialize_task(task) for task in result.scalars().all()]


async def get_timeline_status(
    db: AsyncSession, wedding_id: int, user_id: int
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)
    result = await db.execute(
        select(Task.phase, Task.status, func.count(Task.id))
        .where(Task.wedding_id == wedding_id, Task.deleted_at.is_(None))
        .group_by(Task.phase, Task.status)
    )

    counts: dict[TaskPhase, dict[TaskStatus, int]] = {
        phase: {status: 0 for status in TaskStatus} for phase in PHASE_ORDER
    }
    for phase, status, count in result.all():
        counts[phase][status] = count

    timeline: list[dict[str, Any]] = []
    for phase in PHASE_ORDER:
        total_tasks = sum(counts[phase].values())
        completed_tasks = counts[phase][TaskStatus.done]
        timeline.append(
            {
                "phase": phase.value,
                "completed_tasks": completed_tasks,
                "total_tasks": total_tasks,
                "progress_percent": round((completed_tasks / total_tasks) * 100, 2)
                if total_tasks
                else 0.0,
            }
        )
    return timeline


async def apply_checklist_template(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    wedding_date: date | str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    wedding_date_value = _coerce_date(wedding_date, "wedding_date")

    existing_result = await db.execute(
        select(func.count(Task.id)).where(
            Task.wedding_id == wedding_id,
            Task.deleted_at.is_(None),
            Task.is_template_task.is_(True),
        )
    )
    if existing_result.scalar_one() > 0:
        raise ServiceError("Checklist template has already been applied", status_code=400)

    tasks_by_key: dict[str, Task] = {}
    created_tasks: list[Task] = []
    sort_orders: dict[TaskPhase, int] = {phase: 0 for phase in PHASE_ORDER}

    for blueprint in TEMPLATE_TASKS:
        sort_orders[blueprint.phase] += 1
        task = Task(
            wedding_id=wedding_id,
            title=blueprint.title,
            description=blueprint.description,
            phase=blueprint.phase,
            due_date=(
                _calculate_due_date(blueprint.phase, wedding_date_value, sort_orders[blueprint.phase])
                if wedding_date_value
                else None
            ),
            status=TaskStatus.not_started,
            category=blueprint.category,
            is_template_task=True,
            sort_order=sort_orders[blueprint.phase],
        )
        db.add(task)
        tasks_by_key[blueprint.key] = task
        created_tasks.append(task)

    await db.flush()

    for blueprint in TEMPLATE_TASKS:
        for dependency_key in blueprint.depends_on:
            db.add(
                TaskDependency(
                    task_id=tasks_by_key[blueprint.key].id,
                    depends_on_task_id=tasks_by_key[dependency_key].id,
                )
            )

    await _log_activity(
        db,
        wedding_id=wedding_id,
        user_id=user_id,
        action="apply_checklist_template",
        entity_type="checklist",
        entity_id=wedding_id,
        changes={"created_task_count": len(created_tasks), "wedding_date": wedding_date_value},
    )
    await db.commit()

    return {
        "created_count": len(created_tasks),
        "tasks": [_serialize_task(task) for task in created_tasks],
    }


async def recalculate_due_dates(
    db: AsyncSession, wedding_id: int, wedding_date: date | str
) -> dict[str, Any]:
    wedding_date_value = _coerce_date(wedding_date, "wedding_date")
    if wedding_date_value is None:
        raise ServiceError("wedding_date is required", status_code=400)

    result = await db.execute(
        select(Task)
        .where(
            Task.wedding_id == wedding_id,
            Task.deleted_at.is_(None),
            Task.is_template_task.is_(True),
        )
        .order_by(Task.phase, Task.sort_order, Task.id)
    )
    tasks = list(result.scalars().all())

    for task in tasks:
        task.due_date = _calculate_due_date(task.phase, wedding_date_value, task.sort_order)

    if tasks:
        activity_user_id = await _resolve_activity_user_id(db, wedding_id)
        await _log_activity(
            db,
            wedding_id=wedding_id,
            user_id=activity_user_id,
            action="recalculate_due_dates",
            entity_type="checklist",
            entity_id=wedding_id,
            changes={"task_count": len(tasks), "wedding_date": wedding_date_value},
        )

    await db.commit()
    return {
        "updated_count": len(tasks),
        "wedding_date": wedding_date_value.isoformat(),
        "tasks": [_serialize_task(task) for task in tasks],
    }
