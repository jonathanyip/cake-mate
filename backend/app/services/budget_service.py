"""Budget domain service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import BudgetCategory, Contribution, Expense, Payment, Vendor, Wedding
from app.services.wedding_service import (
    ServiceError,
    check_membership,
    check_write_permission,
    log_activity,
)

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
DEFAULT_BUDGET_CATEGORIES = [
    "Venue & Rentals",
    "Catering & Bar",
    "Photography & Video",
    "Music & Entertainment",
    "Flowers & Decorations",
    "Attire & Beauty",
    "Stationery & Invitations",
    "Favors & Gifts",
    "Transportation",
    "Miscellaneous",
]


def _money(value: Decimal | int | float | str | None) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        amount = value
    else:
        amount = Decimal(str(value))
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def _optional_money(
    value: Decimal | int | float | str | None, field_name: str
) -> Decimal | None:
    if value is None:
        return None
    amount = _money(value)
    if amount < ZERO:
        raise ServiceError(f"{field_name} cannot be negative.")
    return amount


def _payment_status(actual_cost: Decimal | None, paid_total: Decimal) -> str:
    actual = _money(actual_cost)
    paid = _money(paid_total)
    if paid <= ZERO:
        return "unpaid"
    if actual > ZERO and paid < actual:
        return "partial"
    return "paid"


async def _get_wedding(db: AsyncSession, wedding_id: int) -> Wedding:
    wedding = await db.scalar(select(Wedding).where(Wedding.id == wedding_id))
    if wedding is None:
        raise ServiceError("Wedding not found.", 404)
    return wedding


async def _get_category(
    db: AsyncSession, wedding_id: int, category_id: int
) -> BudgetCategory:
    category = await db.scalar(
        select(BudgetCategory).where(
            BudgetCategory.id == category_id,
            BudgetCategory.wedding_id == wedding_id,
        )
    )
    if category is None:
        raise ServiceError("Budget category not found.", 404)
    return category


async def _get_vendor(db: AsyncSession, wedding_id: int, vendor_id: int) -> Vendor:
    vendor = await db.scalar(
        select(Vendor).where(Vendor.id == vendor_id, Vendor.wedding_id == wedding_id)
    )
    if vendor is None:
        raise ServiceError("Vendor not found.", 404)
    return vendor


async def _get_expense(db: AsyncSession, wedding_id: int, expense_id: int) -> Expense:
    expense = await db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.wedding_id == wedding_id)
    )
    if expense is None:
        raise ServiceError("Expense not found.", 404)
    return expense


async def _expense_paid_total(db: AsyncSession, expense_id: int) -> Decimal:
    paid_total = await db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.expense_id == expense_id
        )
    )
    return _money(paid_total)


def _serialize_expense_row(row: Any) -> dict[str, Any]:
    expense = row.Expense
    estimated_cost = _optional_money(expense.estimated_cost, "estimated_cost")
    actual_cost = _optional_money(expense.actual_cost, "actual_cost")
    paid_total = _money(row.paid_total)
    payable_total = _money(actual_cost)
    remaining_balance = max(payable_total - paid_total, ZERO)
    return {
        "id": expense.id,
        "wedding_id": expense.wedding_id,
        "item_name": expense.item_name,
        "category_id": expense.category_id,
        "category_name": row.category_name,
        "estimated_cost": estimated_cost,
        "actual_cost": actual_cost,
        "due_date": expense.due_date,
        "vendor_id": expense.vendor_id,
        "vendor_name": row.vendor_name,
        "notes": expense.notes,
        "amount_paid": paid_total,
        "remaining_balance": remaining_balance,
        "payment_status": _payment_status(actual_cost, paid_total),
        "created_at": expense.created_at,
        "updated_at": expense.updated_at,
    }


async def get_budget_overview(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)
    wedding = await _get_wedding(db, wedding_id)

    expense_totals = (
        select(
            Expense.category_id.label("category_id"),
            func.coalesce(func.sum(Expense.actual_cost), 0).label("actual_total"),
        )
        .where(Expense.wedding_id == wedding_id)
        .group_by(Expense.category_id)
        .subquery()
    )
    payment_totals = (
        select(
            Expense.category_id.label("category_id"),
            func.coalesce(func.sum(Payment.amount), 0).label("paid_total"),
        )
        .join(Expense, Payment.expense_id == Expense.id)
        .where(Expense.wedding_id == wedding_id)
        .group_by(Expense.category_id)
        .subquery()
    )

    result = await db.execute(
        select(
            BudgetCategory.id,
            BudgetCategory.name,
            BudgetCategory.planned_amount,
            BudgetCategory.display_order,
            expense_totals.c.actual_total,
            payment_totals.c.paid_total,
        )
        .outerjoin(expense_totals, expense_totals.c.category_id == BudgetCategory.id)
        .outerjoin(payment_totals, payment_totals.c.category_id == BudgetCategory.id)
        .where(BudgetCategory.wedding_id == wedding_id)
        .order_by(BudgetCategory.display_order, BudgetCategory.name)
    )

    categories: list[dict[str, Any]] = []
    planned_total = ZERO
    actual_total = ZERO
    paid_total = ZERO
    over_budget_categories: list[dict[str, Any]] = []

    for row in result:
        planned_amount = _money(row.planned_amount)
        category_actual_total = _money(row.actual_total)
        category_paid_total = _money(row.paid_total)
        balance = planned_amount - category_actual_total
        remaining_to_pay = max(category_actual_total - category_paid_total, ZERO)
        is_over_budget = category_actual_total > planned_amount
        category_data = {
            "id": row.id,
            "name": row.name,
            "planned_amount": planned_amount,
            "actual_total": category_actual_total,
            "paid_total": category_paid_total,
            "balance": balance,
            "remaining_to_pay": remaining_to_pay,
            "is_over_budget": is_over_budget,
        }
        categories.append(category_data)
        planned_total += planned_amount
        actual_total += category_actual_total
        paid_total += category_paid_total
        if is_over_budget:
            over_budget_categories.append(
                {
                    "id": row.id,
                    "name": row.name,
                    "planned_amount": planned_amount,
                    "actual_total": category_actual_total,
                    "balance": balance,
                }
            )

    total_budget = _money(wedding.total_budget)
    return {
        "wedding_id": wedding_id,
        "currency": wedding.currency,
        "total_budget": total_budget,
        "categories": categories,
        "totals": {
            "planned_amount": planned_total,
            "actual_total": actual_total,
            "paid_total": paid_total,
            "balance": planned_total - actual_total,
            "remaining_to_pay": max(actual_total - paid_total, ZERO),
            "budget_remaining": total_budget - actual_total,
        },
        "over_budget_categories": over_budget_categories,
        "has_over_budget_categories": bool(over_budget_categories),
    }


async def add_expense(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    item_name: str,
    category_id: int,
    estimated_cost: Decimal | int | float | str | None = None,
    actual_cost: Decimal | int | float | str | None = None,
    due_date: date | None = None,
    vendor_id: int | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    category = await _get_category(db, wedding_id, category_id)
    vendor_name = None
    if vendor_id is not None:
        vendor = await _get_vendor(db, wedding_id, vendor_id)
        vendor_name = vendor.name

    expense = Expense(
        wedding_id=wedding_id,
        item_name=item_name,
        category_id=category_id,
        estimated_cost=_optional_money(estimated_cost, "estimated_cost"),
        actual_cost=_optional_money(actual_cost, "actual_cost"),
        due_date=due_date,
        vendor_id=vendor_id,
        notes=notes,
    )
    db.add(expense)
    await db.flush()
    await log_activity(
        db,
        wedding_id,
        user_id,
        action="expense_created",
        entity_type="expense",
        entity_id=expense.id,
        changes={
            "item_name": item_name,
            "category_id": category_id,
            "estimated_cost": expense.estimated_cost,
            "actual_cost": expense.actual_cost,
            "due_date": due_date,
            "vendor_id": vendor_id,
            "notes": notes,
        },
    )
    await db.commit()
    await db.refresh(expense)
    return {
        "id": expense.id,
        "wedding_id": expense.wedding_id,
        "item_name": expense.item_name,
        "category_id": expense.category_id,
        "category_name": category.name,
        "estimated_cost": expense.estimated_cost,
        "actual_cost": expense.actual_cost,
        "due_date": expense.due_date,
        "vendor_id": expense.vendor_id,
        "vendor_name": vendor_name,
        "notes": expense.notes,
        "amount_paid": ZERO,
        "remaining_balance": _money(expense.actual_cost),
        "payment_status": _payment_status(expense.actual_cost, ZERO),
        "created_at": expense.created_at,
        "updated_at": expense.updated_at,
    }


async def update_expense(
    db: AsyncSession, wedding_id: int, user_id: int, expense_id: int, **fields: Any
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    expense = await _get_expense(db, wedding_id, expense_id)

    allowed_fields = {
        "item_name",
        "category_id",
        "estimated_cost",
        "actual_cost",
        "due_date",
        "vendor_id",
        "notes",
    }
    unknown_fields = set(fields) - allowed_fields
    if unknown_fields:
        raise ServiceError(f"Unsupported expense fields: {', '.join(sorted(unknown_fields))}.")
    if not fields:
        raise ServiceError("No expense fields provided for update.")

    category_name = None
    vendor_name = None
    changes: dict[str, Any] = {}

    if "item_name" in fields:
        expense.item_name = fields["item_name"]
        changes["item_name"] = fields["item_name"]
    if "category_id" in fields:
        category = await _get_category(db, wedding_id, fields["category_id"])
        expense.category_id = category.id
        category_name = category.name
        changes["category_id"] = category.id
    if "estimated_cost" in fields:
        expense.estimated_cost = _optional_money(fields["estimated_cost"], "estimated_cost")
        changes["estimated_cost"] = expense.estimated_cost
    if "actual_cost" in fields:
        new_actual_cost = _optional_money(fields["actual_cost"], "actual_cost")
        if new_actual_cost is not None:
            paid_total = await _expense_paid_total(db, expense.id)
            if new_actual_cost < paid_total:
                raise ServiceError(
                    "actual_cost cannot be lower than payments already recorded."
                )
        expense.actual_cost = new_actual_cost
        changes["actual_cost"] = expense.actual_cost
    if "due_date" in fields:
        expense.due_date = fields["due_date"]
        changes["due_date"] = fields["due_date"]
    if "vendor_id" in fields:
        vendor_id = fields["vendor_id"]
        if vendor_id is None:
            expense.vendor_id = None
        else:
            vendor = await _get_vendor(db, wedding_id, vendor_id)
            expense.vendor_id = vendor.id
            vendor_name = vendor.name
        changes["vendor_id"] = expense.vendor_id
    if "notes" in fields:
        expense.notes = fields["notes"]
        changes["notes"] = fields["notes"]

    await db.flush()
    await log_activity(
        db,
        wedding_id,
        user_id,
        action="expense_updated",
        entity_type="expense",
        entity_id=expense.id,
        changes=changes,
    )
    await db.commit()
    await db.refresh(expense)

    if category_name is None:
        category_name = await db.scalar(
            select(BudgetCategory.name).where(BudgetCategory.id == expense.category_id)
        )
    if expense.vendor_id is not None and vendor_name is None:
        vendor_name = await db.scalar(select(Vendor.name).where(Vendor.id == expense.vendor_id))
    paid_total = await _expense_paid_total(db, expense.id)
    return {
        "id": expense.id,
        "wedding_id": expense.wedding_id,
        "item_name": expense.item_name,
        "category_id": expense.category_id,
        "category_name": category_name,
        "estimated_cost": expense.estimated_cost,
        "actual_cost": expense.actual_cost,
        "due_date": expense.due_date,
        "vendor_id": expense.vendor_id,
        "vendor_name": vendor_name,
        "notes": expense.notes,
        "amount_paid": paid_total,
        "remaining_balance": max(_money(expense.actual_cost) - paid_total, ZERO),
        "payment_status": _payment_status(expense.actual_cost, paid_total),
        "created_at": expense.created_at,
        "updated_at": expense.updated_at,
    }


async def get_expenses(
    db: AsyncSession, wedding_id: int, user_id: int, category_id: int | None = None
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)
    if category_id is not None:
        await _get_category(db, wedding_id, category_id)

    payment_totals = (
        select(
            Payment.expense_id.label("expense_id"),
            func.coalesce(func.sum(Payment.amount), 0).label("paid_total"),
        )
        .group_by(Payment.expense_id)
        .subquery()
    )

    stmt = (
        select(
            Expense,
            BudgetCategory.name.label("category_name"),
            Vendor.name.label("vendor_name"),
            payment_totals.c.paid_total.label("paid_total"),
        )
        .join(BudgetCategory, Expense.category_id == BudgetCategory.id)
        .outerjoin(Vendor, Expense.vendor_id == Vendor.id)
        .outerjoin(payment_totals, payment_totals.c.expense_id == Expense.id)
        .where(Expense.wedding_id == wedding_id)
        .order_by(Expense.due_date.is_(None), Expense.due_date, Expense.created_at)
    )
    if category_id is not None:
        stmt = stmt.where(Expense.category_id == category_id)

    result = await db.execute(stmt)
    return [_serialize_expense_row(row) for row in result]


async def record_payment(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    expense_id: int,
    amount: Decimal | int | float | str,
    date: date,
    method: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    expense = await _get_expense(db, wedding_id, expense_id)
    payment_amount = _optional_money(amount, "amount")
    if payment_amount is None or payment_amount <= ZERO:
        raise ServiceError("Payment amount must be greater than zero.")
    if expense.actual_cost is None:
        raise ServiceError("Cannot record a payment without an actual cost.")

    current_paid = await _expense_paid_total(db, expense_id)
    remaining_balance = _money(expense.actual_cost) - current_paid
    if payment_amount > remaining_balance:
        raise ServiceError("Payment amount cannot exceed remaining balance.")

    payment = Payment(
        expense_id=expense_id,
        amount=payment_amount,
        date=date,
        method=method,
        notes=notes,
    )
    db.add(payment)
    await db.flush()
    await log_activity(
        db,
        wedding_id,
        user_id,
        action="payment_recorded",
        entity_type="payment",
        entity_id=payment.id,
        changes={
            "expense_id": expense_id,
            "amount": payment_amount,
            "date": date,
            "method": method,
            "notes": notes,
        },
    )
    await db.commit()
    await db.refresh(payment)

    total_paid = current_paid + payment_amount
    return {
        "id": payment.id,
        "expense_id": payment.expense_id,
        "amount": payment.amount,
        "date": payment.date,
        "method": payment.method,
        "notes": payment.notes,
        "remaining_balance": max(_money(expense.actual_cost) - total_paid, ZERO),
        "payment_status": _payment_status(expense.actual_cost, total_paid),
        "created_at": payment.created_at,
    }


async def get_payment_schedule(
    db: AsyncSession, wedding_id: int, user_id: int
) -> list[dict[str, Any]]:
    await check_membership(db, wedding_id, user_id)

    payment_totals = (
        select(
            Payment.expense_id.label("expense_id"),
            func.coalesce(func.sum(Payment.amount), 0).label("paid_total"),
        )
        .group_by(Payment.expense_id)
        .subquery()
    )

    result = await db.execute(
        select(
            Expense,
            BudgetCategory.name.label("category_name"),
            Vendor.name.label("vendor_name"),
            payment_totals.c.paid_total.label("paid_total"),
        )
        .join(BudgetCategory, Expense.category_id == BudgetCategory.id)
        .outerjoin(Vendor, Expense.vendor_id == Vendor.id)
        .outerjoin(payment_totals, payment_totals.c.expense_id == Expense.id)
        .where(Expense.wedding_id == wedding_id, Expense.due_date.is_not(None))
        .order_by(Expense.due_date, Expense.created_at)
    )

    schedule: list[dict[str, Any]] = []
    for row in result:
        expense_data = _serialize_expense_row(row)
        if expense_data["actual_cost"] is None or expense_data["remaining_balance"] <= ZERO:
            continue
        schedule.append(expense_data)
    return schedule


async def get_contributions(
    db: AsyncSession, wedding_id: int, user_id: int
) -> dict[str, Any]:
    await check_membership(db, wedding_id, user_id)
    result = await db.execute(
        select(Contribution)
        .where(Contribution.wedding_id == wedding_id)
        .order_by(Contribution.created_at, Contribution.id)
    )

    contributions: list[dict[str, Any]] = []
    pledged_total = ZERO
    received_total = ZERO

    for contribution in result.scalars():
        pledged_amount = _money(contribution.pledged_amount)
        received_amount = _money(contribution.received_amount)
        remaining_amount = max(pledged_amount - received_amount, ZERO)
        contributions.append(
            {
                "id": contribution.id,
                "wedding_id": contribution.wedding_id,
                "person_name": contribution.person_name,
                "relationship": contribution.relationship,
                "pledged_amount": pledged_amount,
                "received_amount": received_amount,
                "remaining_amount": remaining_amount,
                "is_fully_received": received_amount >= pledged_amount,
                "notes": contribution.notes,
                "created_at": contribution.created_at,
            }
        )
        pledged_total += pledged_amount
        received_total += received_amount

    return {
        "wedding_id": wedding_id,
        "contributions": contributions,
        "totals": {
            "pledged_amount": pledged_total,
            "received_amount": received_total,
            "remaining_amount": max(pledged_total - received_total, ZERO),
        },
    }


async def add_contribution(
    db: AsyncSession,
    wedding_id: int,
    user_id: int,
    person_name: str,
    pledged_amount: Decimal | int | float | str = 0,
    received_amount: Decimal | int | float | str = 0,
    relationship: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    contribution = Contribution(
        wedding_id=wedding_id,
        person_name=person_name,
        pledged_amount=_optional_money(pledged_amount, "pledged_amount") or ZERO,
        received_amount=_optional_money(received_amount, "received_amount") or ZERO,
        relationship=relationship,
        notes=notes,
    )
    db.add(contribution)
    await db.flush()
    await log_activity(
        db,
        wedding_id,
        user_id,
        action="contribution_created",
        entity_type="contribution",
        entity_id=contribution.id,
        changes={
            "person_name": person_name,
            "pledged_amount": contribution.pledged_amount,
            "received_amount": contribution.received_amount,
            "relationship": relationship,
            "notes": notes,
        },
    )
    await db.commit()
    await db.refresh(contribution)
    return {
        "id": contribution.id,
        "wedding_id": contribution.wedding_id,
        "person_name": contribution.person_name,
        "relationship": contribution.relationship,
        "pledged_amount": _money(contribution.pledged_amount),
        "received_amount": _money(contribution.received_amount),
        "remaining_amount": max(
            _money(contribution.pledged_amount) - _money(contribution.received_amount),
            ZERO,
        ),
        "is_fully_received": _money(contribution.received_amount)
        >= _money(contribution.pledged_amount),
        "notes": contribution.notes,
        "created_at": contribution.created_at,
    }


async def update_contribution(
    db: AsyncSession, wedding_id: int, user_id: int, contribution_id: int, **fields: Any
) -> dict[str, Any]:
    await check_write_permission(db, wedding_id, user_id)
    contribution = await db.scalar(
        select(Contribution).where(
            Contribution.id == contribution_id,
            Contribution.wedding_id == wedding_id,
        )
    )
    if contribution is None:
        raise ServiceError("Contribution not found.", 404)

    allowed_fields = {
        "person_name",
        "pledged_amount",
        "received_amount",
        "relationship",
        "notes",
    }
    unknown_fields = set(fields) - allowed_fields
    if unknown_fields:
        raise ServiceError(
            f"Unsupported contribution fields: {', '.join(sorted(unknown_fields))}."
        )
    if not fields:
        raise ServiceError("No contribution fields provided for update.")

    changes: dict[str, Any] = {}
    if "person_name" in fields:
        contribution.person_name = fields["person_name"]
        changes["person_name"] = fields["person_name"]
    if "pledged_amount" in fields:
        contribution.pledged_amount = (
            _optional_money(fields["pledged_amount"], "pledged_amount") or ZERO
        )
        changes["pledged_amount"] = contribution.pledged_amount
    if "received_amount" in fields:
        contribution.received_amount = (
            _optional_money(fields["received_amount"], "received_amount") or ZERO
        )
        changes["received_amount"] = contribution.received_amount
    if "relationship" in fields:
        contribution.relationship = fields["relationship"]
        changes["relationship"] = fields["relationship"]
    if "notes" in fields:
        contribution.notes = fields["notes"]
        changes["notes"] = fields["notes"]

    await db.flush()
    await log_activity(
        db,
        wedding_id,
        user_id,
        action="contribution_updated",
        entity_type="contribution",
        entity_id=contribution.id,
        changes=changes,
    )
    await db.commit()
    await db.refresh(contribution)
    pledged_amount = _money(contribution.pledged_amount)
    received_amount = _money(contribution.received_amount)
    return {
        "id": contribution.id,
        "wedding_id": contribution.wedding_id,
        "person_name": contribution.person_name,
        "relationship": contribution.relationship,
        "pledged_amount": pledged_amount,
        "received_amount": received_amount,
        "remaining_amount": max(pledged_amount - received_amount, ZERO),
        "is_fully_received": received_amount >= pledged_amount,
        "notes": contribution.notes,
        "created_at": contribution.created_at,
    }


async def create_default_categories(
    db: AsyncSession, wedding_id: int
) -> list[dict[str, Any]]:
    await _get_wedding(db, wedding_id)
    existing_names = set(
        (
            await db.execute(
                select(BudgetCategory.name).where(BudgetCategory.wedding_id == wedding_id)
            )
        ).scalars()
    )

    for index, name in enumerate(DEFAULT_BUDGET_CATEGORIES, start=1):
        if name in existing_names:
            continue
        db.add(
            BudgetCategory(
                wedding_id=wedding_id,
                name=name,
                display_order=index,
            )
        )

    await db.commit()
    result = await db.execute(
        select(BudgetCategory)
        .where(BudgetCategory.wedding_id == wedding_id)
        .order_by(BudgetCategory.display_order, BudgetCategory.name)
    )
    return [
        {
            "id": category.id,
            "wedding_id": category.wedding_id,
            "name": category.name,
            "planned_amount": category.planned_amount,
            "display_order": category.display_order,
        }
        for category in result.scalars()
    ]
