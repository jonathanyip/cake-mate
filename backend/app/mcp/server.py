"""FastMCP server and tool handlers for CakeMate."""

import time
from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Awaitable, Callable, Optional

from fastmcp import FastMCP
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session_factory
from app.mcp.resources import register_resources
from app.models.models import InvitationStatus, PipelineStatus, Vendor
from app.services import budget_service, guest_service, seating_service, task_service, vendor_service, wedding_service
from app.services.wedding_service import ServiceError

mcp = FastMCP(
    "CakeMate",
    instructions=(
        "CakeMate is a wedding planning assistant. Tools operate on the user\'s active wedding "
        "unless a selection tool is used to switch context."
    ),
)


class _ActiveWeddingCache:
    """Bounded TTL cache for active wedding selections.

    Prevents unbounded memory growth and stale context leakage by
    evicting entries after ``ttl`` seconds and capping at ``max_size``.
    """

    def __init__(self, *, max_size: int = 1000, ttl: int = 3600) -> None:
        self._data: OrderedDict[int, tuple[int, float]] = OrderedDict()
        self._max_size = max_size
        self._ttl = ttl

    def get(self, user_id: int) -> int | None:
        entry = self._data.get(user_id)
        if entry is None:
            return None
        wedding_id, ts = entry
        if time.monotonic() - ts > self._ttl:
            self._data.pop(user_id, None)
            return None
        # Move to end (most-recently used)
        self._data.move_to_end(user_id)
        return wedding_id

    def set(self, user_id: int, wedding_id: int) -> None:
        self._data[user_id] = (wedding_id, time.monotonic())
        self._data.move_to_end(user_id)
        while len(self._data) > self._max_size:
            self._data.popitem(last=False)

    def pop(self, user_id: int) -> None:
        self._data.pop(user_id, None)


ACTIVE_WEDDINGS = _ActiveWeddingCache()
DEFAULT_PAYMENT_WINDOW_DAYS = 14
DEFAULT_STALE_VENDOR_DAYS = 21


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    return value


def _error_response(exc: ServiceError) -> dict[str, str]:
    return {"error": exc.__class__.__name__, "message": exc.message}


def _parse_date(value: Optional[str], field_name: str) -> Optional[date]:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ServiceError(f"Invalid {field_name}: {value}", 400) from exc


async def _run_with_session(
    operation: Callable[[AsyncSession], Awaitable[Any]],
) -> dict[str, Any] | list[Any]:
    async with get_session_factory()() as db:
        try:
            result = await operation(db)
            return _json_safe(result)
        except ServiceError as exc:
            await db.rollback()
            return _error_response(exc)
        except Exception:
            await db.rollback()
            raise


async def _resolve_active_wedding_id(db: AsyncSession, user_id: int) -> int:
    selected_wedding_id = ACTIVE_WEDDINGS.get(user_id)
    if selected_wedding_id is not None:
        try:
            await wedding_service.check_membership(db, selected_wedding_id, user_id)
            return selected_wedding_id
        except ServiceError:
            ACTIVE_WEDDINGS.pop(user_id)

    weddings = await wedding_service.list_weddings(db, user_id)
    if not weddings:
        raise ServiceError("No weddings found for this user. Create a wedding first.", 404)
    if len(weddings) == 1:
        wedding_id = int(weddings[0]["id"])
        ACTIVE_WEDDINGS.set(user_id, wedding_id)
        return wedding_id
    raise ServiceError(
        "No active wedding selected. Call set_active_wedding before using this tool.",
        400,
    )


async def _get_active_wedding_payload(db: AsyncSession, user_id: int) -> dict[str, Any]:
    wedding_id = await _resolve_active_wedding_id(db, user_id)
    wedding = await wedding_service.get_wedding(db, wedding_id, user_id)
    return {"active_wedding_id": wedding_id, "wedding": wedding}


def _decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _preview_names(items: list[dict[str, Any]], limit: int = 5) -> str:
    names = [str(item.get("name") or item.get("item_name") or item.get("title")) for item in items]
    names = [name for name in names if name]
    if not names:
        return ""
    if len(names) <= limit:
        return ", ".join(names)
    return f"{', '.join(names[:limit])}, and {len(names) - limit} more"


def _priority_from_score(score: int) -> str:
    if score >= 85:
        return "high"
    if score >= 50:
        return "medium"
    return "low"


def _build_action(
    *,
    score: int,
    domain: str,
    action: str,
    detail: str,
    suggested_tool: str,
    suggested_args: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "priority": _priority_from_score(score),
        "priority_score": score,
        "domain": domain,
        "action": action,
        "detail": detail,
        "suggested_tool": suggested_tool,
        "suggested_args": suggested_args or {},
    }


async def _build_next_actions(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    payment_window_days: int,
    vendor_research_days: int,
) -> dict[str, Any]:
    if payment_window_days < 0:
        raise ServiceError("payment_window_days must be non-negative", 400)
    if vendor_research_days < 0:
        raise ServiceError("vendor_research_days must be non-negative", 400)

    context = await wedding_service.get_wedding_context(db, wedding_id, user_id)
    wedding = context["wedding"]
    days_until_wedding = wedding.get("days_until_wedding")
    today = date.today()
    actions: list[dict[str, Any]] = []

    overdue_tasks = await task_service.get_overdue_tasks(db, wedding_id, user_id)
    if overdue_tasks:
        next_task = overdue_tasks[0]
        actions.append(
            _build_action(
                score=95 + min(len(overdue_tasks), 5),
                domain="tasks",
                action=f"{len(overdue_tasks)} task(s) are overdue",
                detail=(
                    f"Start with '{next_task['title']}'"
                    + (
                        f", due {next_task['due_date']}."
                        if next_task.get("due_date")
                        else "."
                    )
                ),
                suggested_tool="get_overdue_tasks",
                suggested_args={},
            )
        )

    budget_overview = await budget_service.get_budget_overview(db, wedding_id, user_id)
    over_budget_categories = sorted(
        budget_overview.get("over_budget_categories", []),
        key=lambda category: _decimal(category.get("actual_total")) - _decimal(category.get("planned_amount")),
        reverse=True,
    )
    if over_budget_categories:
        top_category = over_budget_categories[0]
        overspend = _decimal(top_category.get("actual_total")) - _decimal(top_category.get("planned_amount"))
        actions.append(
            _build_action(
                score=80 + min(len(over_budget_categories) * 3, 10),
                domain="budget",
                action=f"{len(over_budget_categories)} budget category(s) are over plan",
                detail=(
                    f"{top_category['name']} is over by {budget_overview['currency']} {overspend}."
                    if budget_overview.get("currency")
                    else f"{top_category['name']} is over by {overspend}."
                ),
                suggested_tool="get_budget_overview",
                suggested_args={},
            )
        )

    payment_schedule = await budget_service.get_payment_schedule(db, wedding_id, user_id)
    due_soon: list[tuple[int, dict[str, Any]]] = []
    for payment in payment_schedule:
        due_date_value = _parse_date(payment.get("due_date"), "due_date") if isinstance(payment.get("due_date"), str) else payment.get("due_date")
        if due_date_value is None:
            continue
        days_until_due = (due_date_value - today).days
        if 0 <= days_until_due <= payment_window_days:
            due_soon.append((days_until_due, payment))
    due_soon.sort(key=lambda item: (item[0], item[1].get("item_name", "")))
    if due_soon:
        due_in_days, payment = due_soon[0]
        score = 88 if due_in_days <= 7 else 65
        actions.append(
            _build_action(
                score=score,
                domain="budget",
                action=(
                    f"Payment due in {due_in_days} day(s): {payment['item_name']}"
                    if due_in_days
                    else f"Payment due today: {payment['item_name']}"
                ),
                detail=(
                    f"Remaining balance: {budget_overview['currency']} {payment['remaining_balance']} by {payment['due_date']}."
                    if budget_overview.get("currency")
                    else f"Remaining balance: {payment['remaining_balance']} by {payment['due_date']}."
                ),
                suggested_tool="get_payment_schedule",
                suggested_args={},
            )
        )

    pending_rsvps = await guest_service.get_guest_list(
        db,
        wedding_id,
        user_id,
        {"rsvp_status": "pending", "invitation_status": InvitationStatus.invited.value},
    )
    if pending_rsvps:
        rsvp_score = 82 if days_until_wedding is not None and days_until_wedding <= 90 else 58
        actions.append(
            _build_action(
                score=rsvp_score + min(len(pending_rsvps), 10),
                domain="guests",
                action=f"{len(pending_rsvps)} invited guest(s) still need to RSVP",
                detail=f"Pending households: {_preview_names(pending_rsvps)}.",
                suggested_tool="get_guest_list",
                suggested_args={"filters": {"rsvp_status": "pending", "invitation_status": "invited"}},
            )
        )

    vendor_result = await db.execute(
        select(Vendor).where(
            Vendor.wedding_id == wedding_id,
            Vendor.deleted_at.is_(None),
            Vendor.pipeline_status == PipelineStatus.researching,
        )
    )
    stale_vendors: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for vendor in vendor_result.scalars().all():
        if vendor.created_at is None:
            continue
        age_days = max((datetime.utcnow() - vendor.created_at).days, 0)
        if age_days >= vendor_research_days:
            stale_vendors[vendor.category].append({
                "id": vendor.id,
                "name": vendor.name,
                "age_days": age_days,
            })
    if stale_vendors:
        category, vendors = max(stale_vendors.items(), key=lambda item: len(item[1]))
        oldest_vendor = max(vendors, key=lambda item: item["age_days"])
        vendor_score = 75 if days_until_wedding is not None and days_until_wedding <= 240 else 52
        actions.append(
            _build_action(
                score=vendor_score + min(len(vendors), 8),
                domain="vendors",
                action=f"{len(vendors)} {category} vendor(s) have been in research too long",
                detail=(
                    f"Oldest: {oldest_vendor['name']} at {oldest_vendor['age_days']} day(s) in researching."
                ),
                suggested_tool="get_vendor_pipeline",
                suggested_args={"category": category},
            )
        )

    unseated_guests = await seating_service.get_unseated_guests(db, wedding_id, user_id)
    unseated_list = unseated_guests.get("guests", [])
    if unseated_list:
        seating_score = 85 if days_until_wedding is not None and days_until_wedding <= 45 else 45
        actions.append(
            _build_action(
                score=seating_score + min(len(unseated_list), 10),
                domain="seating",
                action=f"{len(unseated_list)} attending guest(s) still need seats",
                detail=(
                    f"Unseated guests: {_preview_names(unseated_list)}. "
                    f"Total unseated seats: {unseated_guests['summary']['total_unseated_seats']}."
                ),
                suggested_tool="get_unseated_guests",
                suggested_args={},
            )
        )

    actions.sort(key=lambda item: item["priority_score"], reverse=True)
    if not actions:
        actions.append(
            _build_action(
                score=10,
                domain="planning",
                action="No urgent planning issues detected",
                detail="Current data looks on track. Review the overview to decide on the next improvement.",
                suggested_tool="get_planning_overview",
                suggested_args={},
            )
        )

    return {
        "wedding_id": wedding_id,
        "planning_phase": wedding.get("planning_phase"),
        "days_until_wedding": days_until_wedding,
        "actions": actions,
    }


@mcp.tool()
async def list_weddings(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """List all weddings the user can access so one can be selected as active."""
    return await _run_with_session(lambda db: wedding_service.list_weddings(db, user_id))


@mcp.tool()
async def set_active_wedding(user_id: int, wedding_id: int) -> dict[str, Any]:
    """Select the wedding that subsequent MCP tools should use for this user."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding = await wedding_service.get_wedding(db, wedding_id, user_id)
        ACTIVE_WEDDINGS.set(user_id, wedding_id)
        return {"active_wedding_id": wedding_id, "wedding": wedding}

    return await _run_with_session(operation)


@mcp.tool()
async def create_wedding(
    user_id: int,
    couple_name_1: str,
    couple_name_2: str,
    date: Optional[str] = None,
    total_budget: Optional[float] = None,
    fields: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Create a wedding and make it the active wedding for the user."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding = await wedding_service.create_wedding(
            db,
            user_id,
            couple_name_1,
            couple_name_2,
            date,
            total_budget,
            **(fields or {}),
        )
        ACTIVE_WEDDINGS.set(user_id, wedding["id"])
        return {"active_wedding_id": wedding["id"], "wedding": wedding}

    return await _run_with_session(operation)


@mcp.tool()
async def get_active_wedding(user_id: int) -> dict[str, Any]:
    """Return the currently active wedding, auto-selecting it when only one exists."""
    return await _run_with_session(lambda db: _get_active_wedding_payload(db, user_id))


@mcp.tool()
async def update_wedding(user_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update active wedding settings like names, date, location, budget, theme, or status."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await wedding_service.update_wedding(db, wedding_id, user_id, **fields)

    return await _run_with_session(operation)


@mcp.tool()
async def get_wedding_context(user_id: int) -> dict[str, Any]:
    """Return a rich snapshot of the active wedding with progress and key planning stats."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await wedding_service.get_wedding_context(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_planning_overview(user_id: int) -> dict[str, Any]:
    """Return high-level status across guests, budget, vendors, seating, and tasks."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await wedding_service.get_planning_overview(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_next_actions(
    user_id: int,
    payment_window_days: int = DEFAULT_PAYMENT_WINDOW_DAYS,
    vendor_research_days: int = DEFAULT_STALE_VENDOR_DAYS,
) -> dict[str, Any]:
    """Recommend prioritized next planning actions for the active wedding based on current state."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await _build_next_actions(
            db,
            wedding_id,
            user_id,
            payment_window_days,
            vendor_research_days,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def get_timeline_status(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """Return checklist progress by timeline phase for the active wedding."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await task_service.get_timeline_status(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_guest_list(
    user_id: int,
    filters: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]] | dict[str, str]:
    """List guests for the active wedding with optional filters like side, RSVP, or invitation status."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.get_guest_list(db, wedding_id, user_id, filters)

    return await _run_with_session(operation)


@mcp.tool()
async def add_guest(
    user_id: int,
    name: str,
    side: str,
    head_count: int = 1,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    address: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Add a single guest to the active wedding guest list."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.add_guest(
            db,
            wedding_id,
            user_id,
            name,
            side,
            head_count,
            email,
            phone,
            address,
            notes,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def add_guests_bulk(user_id: int, guests: list[dict[str, Any]]) -> list[dict[str, Any]] | dict[str, str]:
    """Add multiple guests to the active wedding in one batch operation."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.add_guests_bulk(db, wedding_id, user_id, guests)

    return await _run_with_session(operation)


@mcp.tool()
async def update_guest(user_id: int, guest_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update guest details, RSVP state, meal choice, or dietary restrictions for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.update_guest(db, wedding_id, guest_id, user_id, **fields)

    return await _run_with_session(operation)


@mcp.tool()
async def remove_guest(user_id: int, guest_id: int) -> dict[str, Any]:
    """Remove a guest from the active wedding and clear any seating assignment."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.remove_guest(db, wedding_id, guest_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_guest_summary(user_id: int, summary_type: str) -> dict[str, Any]:
    """Return RSVP, meal, or dietary summary counts for the active wedding guest list."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.get_guest_summary(db, wedding_id, user_id, summary_type)

    return await _run_with_session(operation)


@mcp.tool()
async def get_meal_options(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """Return the meal options configured for the active wedding."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.get_meal_options(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def set_meal_options(user_id: int, options: list[dict[str, Any]]) -> list[dict[str, Any]] | dict[str, str]:
    """Create or update meal options available to guests in the active wedding."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.set_meal_options(db, wedding_id, user_id, options)

    return await _run_with_session(operation)


@mcp.tool()
async def get_dietary_options(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """Return dietary restriction options configured for the active wedding."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.get_dietary_options(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def set_dietary_options(user_id: int, options: list[dict[str, Any]]) -> list[dict[str, Any]] | dict[str, str]:
    """Create or update dietary restriction options for the active wedding."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await guest_service.set_dietary_options(db, wedding_id, user_id, options)

    return await _run_with_session(operation)


@mcp.tool()
async def get_budget_overview(user_id: int) -> dict[str, Any]:
    """Return budget totals, category balances, and over-budget warnings for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.get_budget_overview(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def add_expense(
    user_id: int,
    item_name: str,
    category_id: int,
    estimated_cost: Optional[float] = None,
    actual_cost: Optional[float] = None,
    due_date: Optional[str] = None,
    vendor_id: Optional[int] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Add an expense line item to the active wedding budget."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.add_expense(
            db,
            wedding_id,
            user_id,
            item_name,
            category_id,
            estimated_cost,
            actual_cost,
            _parse_date(due_date, "due_date"),
            vendor_id,
            notes,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def update_expense(user_id: int, expense_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update expense details like cost, due date, vendor link, category, or notes."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        normalized_fields = dict(fields)
        if "due_date" in normalized_fields:
            normalized_fields["due_date"] = _parse_date(normalized_fields["due_date"], "due_date")
        return await budget_service.update_expense(db, wedding_id, user_id, expense_id, **normalized_fields)

    return await _run_with_session(operation)


@mcp.tool()
async def record_payment(
    user_id: int,
    expense_id: int,
    amount: float,
    date: str,
    method: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Record a payment against an expense for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.record_payment(
            db,
            wedding_id,
            user_id,
            expense_id,
            amount,
            _parse_date(date, "date"),
            method,
            notes,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def get_payment_schedule(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """Return upcoming budget payments for the active wedding sorted by due date."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.get_payment_schedule(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_contributions(user_id: int) -> dict[str, Any]:
    """Return pledged and received contribution details for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.get_contributions(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def add_contribution(
    user_id: int,
    person_name: str,
    pledged_amount: float = 0,
    received_amount: float = 0,
    relationship: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Add a contribution pledge or payment source to the active wedding budget."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await budget_service.add_contribution(
            db,
            wedding_id,
            user_id,
            person_name,
            pledged_amount,
            received_amount,
            relationship,
            notes,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def get_vendor_pipeline(
    user_id: int,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """Return active wedding vendors grouped by pipeline stage, optionally filtered by category."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await vendor_service.get_vendor_pipeline(db, wedding_id, user_id, category)

    return await _run_with_session(operation)


@mcp.tool()
async def add_vendor(
    user_id: int,
    name: str,
    category: str,
    fields: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Add a vendor to the active wedding in the researching stage."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await vendor_service.add_vendor(db, wedding_id, user_id, name, category, **(fields or {}))

    return await _run_with_session(operation)


@mcp.tool()
async def update_vendor(user_id: int, vendor_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update vendor details or advance vendor pipeline state for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await vendor_service.update_vendor(db, wedding_id, user_id, vendor_id, **fields)

    return await _run_with_session(operation)


@mcp.tool()
async def book_vendor(user_id: int, vendor_id: int) -> dict[str, Any]:
    """Book a quoted vendor and ensure the related budget entry exists."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await vendor_service.book_vendor(db, wedding_id, user_id, vendor_id)

    return await _run_with_session(operation)


@mcp.tool()
async def compare_vendors(user_id: int, category: str) -> dict[str, Any]:
    """Compare vendors side by side for a category in the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await vendor_service.compare_vendors(db, wedding_id, user_id, category)

    return await _run_with_session(operation)


@mcp.tool()
async def get_checklist(
    user_id: int,
    phase: Optional[str] = None,
) -> list[dict[str, Any]] | dict[str, str]:
    """Return checklist tasks for the active wedding, optionally filtered by timeline phase."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await task_service.get_checklist(db, wedding_id, user_id, phase)

    return await _run_with_session(operation)


@mcp.tool()
async def update_task(
    user_id: int,
    task_id: int,
    status: Optional[str] = None,
    fields: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Update a task's workflow status or editable fields for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        if status is not None and fields:
            raise ServiceError("Provide either status or fields when updating a task, not both.", 400)
        if status is not None:
            return await task_service.update_task_status(db, wedding_id, user_id, task_id, status)
        if fields:
            return await task_service.update_task(db, wedding_id, user_id, task_id, **fields)
        raise ServiceError("No task update payload provided.", 400)

    return await _run_with_session(operation)


@mcp.tool()
async def add_task(
    user_id: int,
    title: str,
    phase: str,
    due_date: Optional[str] = None,
    description: Optional[str] = None,
    assigned_to: Optional[int] = None,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """Add a custom task to the active wedding checklist."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await task_service.add_task(
            db,
            wedding_id,
            user_id,
            title,
            phase,
            due_date,
            description,
            assigned_to,
            category,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def get_upcoming_tasks(user_id: int, days: int = 7) -> list[dict[str, Any]] | dict[str, str]:
    """Return active wedding tasks due within the requested number of days."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await task_service.get_upcoming_tasks(db, wedding_id, user_id, days)

    return await _run_with_session(operation)


@mcp.tool()
async def get_overdue_tasks(user_id: int) -> list[dict[str, Any]] | dict[str, str]:
    """Return all active wedding checklist tasks that are past due and still open."""

    async def operation(db: AsyncSession) -> list[dict[str, Any]]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await task_service.get_overdue_tasks(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_seating_chart(user_id: int) -> dict[str, Any]:
    """Return the seating chart, table occupancy, and summary totals for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.get_seating_chart(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_table_details(user_id: int, table_id: int) -> dict[str, Any]:
    """Return a table's seated guests, remaining capacity, and dietary mix."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.get_table_details(db, wedding_id, user_id, table_id)

    return await _run_with_session(operation)


@mcp.tool()
async def add_table(
    user_id: int,
    name: str,
    capacity: int,
    table_type: str = "round",
    position_x: Optional[int] = None,
    position_y: Optional[int] = None,
) -> dict[str, Any]:
    """Add a seating table to the active wedding layout."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.add_table(
            db,
            wedding_id,
            user_id,
            name,
            capacity,
            table_type,
            position_x,
            position_y,
        )

    return await _run_with_session(operation)


@mcp.tool()
async def update_table(user_id: int, table_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update table name, capacity, type, or layout position for the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.update_table(db, wedding_id, user_id, table_id, **fields)

    return await _run_with_session(operation)


@mcp.tool()
async def assign_seat(user_id: int, guest_id: int, table_id: int) -> dict[str, Any]:
    """Assign an attending guest to a table in the active wedding seating plan."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.assign_seat(db, wedding_id, user_id, guest_id, table_id)

    return await _run_with_session(operation)


@mcp.tool()
async def remove_seat(user_id: int, guest_id: int) -> dict[str, Any]:
    """Remove a guest's table assignment in the active wedding seating plan."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.remove_seat(db, wedding_id, user_id, guest_id)

    return await _run_with_session(operation)


@mcp.tool()
async def get_unseated_guests(user_id: int) -> dict[str, Any]:
    """Return attending guests who still need a table assignment in the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.get_unseated_guests(db, wedding_id, user_id)

    return await _run_with_session(operation)


@mcp.tool()
async def suggest_seating(user_id: int, strategy: str = "by_side") -> dict[str, Any]:
    """Suggest seating assignments for unseated guests using a supported strategy."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        return await seating_service.suggest_seating(db, wedding_id, user_id, strategy)

    return await _run_with_session(operation)


@mcp.tool()
async def apply_template(
    user_id: int,
    template_name: str,
    wedding_date: Optional[str] = None,
) -> dict[str, Any]:
    """Apply the checklist or budget template to the active wedding."""

    async def operation(db: AsyncSession) -> dict[str, Any]:
        wedding_id = await _resolve_active_wedding_id(db, user_id)
        normalized_name = template_name.strip().lower()
        if normalized_name == "checklist":
            wedding = await wedding_service.get_wedding(db, wedding_id, user_id)
            result = await task_service.apply_checklist_template(
                db,
                wedding_id,
                user_id,
                wedding_date or wedding.get("date"),
            )
            return {"template_name": normalized_name, **result}
        if normalized_name == "budget":
            await wedding_service.check_write_permission(db, wedding_id, user_id)
            categories = await budget_service.create_default_categories(db, wedding_id)
            return {
                "template_name": normalized_name,
                "created_count": len(categories),
                "categories": categories,
            }
        raise ServiceError("Unsupported template. Supported templates: checklist, budget", 400)

    return await _run_with_session(operation)


register_resources(mcp)
mcp_app = mcp.http_app()

__all__ = ["ACTIVE_WEDDINGS", "mcp", "mcp_app"]
