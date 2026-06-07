"""SQLAlchemy models for all MVP entities."""

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship as orm_relationship

from app.database import Base

# Use JSON type that works with both PostgreSQL and SQLite
from sqlalchemy.types import JSON


# --- Enums ---


class WeddingRole(str, enum.Enum):
    owner = "owner"
    partner = "partner"
    planner = "planner"
    viewer = "viewer"


class WeddingStatus(str, enum.Enum):
    planning = "planning"
    completed = "completed"
    archived = "archived"


class InvitationStatus(str, enum.Enum):
    not_sent = "not_sent"
    save_the_date_sent = "save_the_date_sent"
    invited = "invited"


class RSVPStatus(str, enum.Enum):
    pending = "pending"
    attending = "attending"
    declined = "declined"
    not_sure = "not_sure"


class PipelineStatus(str, enum.Enum):
    researching = "researching"
    contacted = "contacted"
    quoted = "quoted"
    booked = "booked"
    rejected = "rejected"


class TaskStatus(str, enum.Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    done = "done"
    skipped = "skipped"


class TaskPhase(str, enum.Enum):
    month_12 = "12mo"
    month_10_11 = "10-11mo"
    month_8_9 = "8-9mo"
    month_6_7 = "6-7mo"
    month_4_5 = "4-5mo"
    month_2_3 = "2-3mo"
    month_1 = "1mo"
    wedding_day = "wedding-day"


class TableType(str, enum.Enum):
    round = "round"
    rectangular = "rectangular"
    custom = "custom"


# --- Models ---


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(50), nullable=False, default="google")
    auth_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    memberships: Mapped[list["WeddingMember"]] = orm_relationship(back_populates="user")

    __table_args__ = (
        UniqueConstraint("auth_provider", "auth_id", name="uq_user_auth"),
    )


class Wedding(Base):
    __tablename__ = "weddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    couple_name_1: Mapped[str] = mapped_column(String(255), nullable=False)
    couple_name_2: Mapped[str] = mapped_column(String(255), nullable=False)
    couple_side_1: Mapped[str] = mapped_column(String(50), default="bride")
    couple_side_2: Mapped[str] = mapped_column(String(50), default="groom")
    date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    timezone: Mapped[str] = mapped_column(String(50), default="America/New_York")
    total_budget: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    theme: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[WeddingStatus] = mapped_column(
        Enum(WeddingStatus), default=WeddingStatus.planning
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    members: Mapped[list["WeddingMember"]] = orm_relationship(back_populates="wedding")
    guests: Mapped[list["Guest"]] = orm_relationship(back_populates="wedding")
    meal_options: Mapped[list["MealOption"]] = orm_relationship(back_populates="wedding")
    dietary_options: Mapped[list["DietaryOption"]] = orm_relationship(back_populates="wedding")
    budget_categories: Mapped[list["BudgetCategory"]] = orm_relationship(back_populates="wedding")
    expenses: Mapped[list["Expense"]] = orm_relationship(back_populates="wedding")
    contributions: Mapped[list["Contribution"]] = orm_relationship(back_populates="wedding")
    vendors: Mapped[list["Vendor"]] = orm_relationship(back_populates="wedding")
    tasks: Mapped[list["Task"]] = orm_relationship(back_populates="wedding")
    seating_tables: Mapped[list["SeatingTable"]] = orm_relationship(back_populates="wedding")
    modules: Mapped[list["WeddingModule"]] = orm_relationship(back_populates="wedding")
    activities: Mapped[list["WeddingActivity"]] = orm_relationship(back_populates="wedding")


class WeddingMember(Base):
    __tablename__ = "wedding_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    role: Mapped[WeddingRole] = mapped_column(Enum(WeddingRole), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    user: Mapped["User"] = orm_relationship(back_populates="memberships")
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="members")

    __table_args__ = (
        UniqueConstraint("user_id", "wedding_id", name="uq_wedding_member"),
    )


class WeddingModule(Base):
    __tablename__ = "wedding_modules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    module_name: Mapped[str] = mapped_column(String(100), nullable=False)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="modules")


class Guest(Base):
    __tablename__ = "guests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    side: Mapped[str] = mapped_column(String(50), nullable=False)
    head_count: Mapped[int] = mapped_column(Integer, default=1)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    invitation_status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus), default=InvitationStatus.not_sent
    )
    rsvp_status: Mapped[RSVPStatus] = mapped_column(
        Enum(RSVPStatus), default=RSVPStatus.pending
    )
    meal_choice_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("meal_options.id"), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="guests")
    meal_choice: Mapped[Optional["MealOption"]] = orm_relationship()
    dietary_restrictions: Mapped[list["GuestDietaryRestriction"]] = orm_relationship(
        back_populates="guest", cascade="all, delete-orphan"
    )
    seat_assignment: Mapped[Optional["SeatAssignment"]] = orm_relationship(
        back_populates="guest", uselist=False
    )

    __table_args__ = (
        CheckConstraint("head_count > 0", name="ck_guest_head_count_positive"),
        Index("ix_guest_wedding_rsvp", "wedding_id", "rsvp_status"),
        Index("ix_guest_wedding_side", "wedding_id", "side"),
    )


class MealOption(Base):
    __tablename__ = "meal_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cost_per_person: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="meal_options")

    __table_args__ = (
        UniqueConstraint("wedding_id", "name", name="uq_meal_option_name"),
    )


class DietaryOption(Base):
    __tablename__ = "dietary_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="dietary_options")

    __table_args__ = (
        UniqueConstraint("wedding_id", "name", name="uq_dietary_option_name"),
    )


class GuestDietaryRestriction(Base):
    __tablename__ = "guest_dietary_restrictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guests.id"), nullable=False)
    dietary_option_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("dietary_options.id"), nullable=True
    )
    custom_restriction: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    guest: Mapped["Guest"] = orm_relationship(back_populates="dietary_restrictions")
    dietary_option: Mapped[Optional["DietaryOption"]] = orm_relationship()


class BudgetCategory(Base):
    __tablename__ = "budget_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    planned_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="budget_categories")
    expenses: Mapped[list["Expense"]] = orm_relationship(back_populates="category")

    __table_args__ = (
        UniqueConstraint("wedding_id", "name", name="uq_budget_category_name"),
    )


class Expense(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("budget_categories.id"), nullable=False)
    estimated_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    actual_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="expenses")
    category: Mapped["BudgetCategory"] = orm_relationship(back_populates="expenses")
    vendor: Mapped[Optional["Vendor"]] = orm_relationship()
    payments: Mapped[list["Payment"]] = orm_relationship(
        back_populates="expense", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "estimated_cost IS NULL OR estimated_cost >= 0",
            name="ck_expense_estimated_cost_nonneg",
        ),
        CheckConstraint(
            "actual_cost IS NULL OR actual_cost >= 0",
            name="ck_expense_actual_cost_nonneg",
        ),
        Index("ix_expense_wedding_category", "wedding_id", "category_id"),
        Index("ix_expense_wedding_due_date", "wedding_id", "due_date"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expenses.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    expense: Mapped["Expense"] = orm_relationship(back_populates="payments")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
    )


class Contribution(Base):
    __tablename__ = "contributions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    person_name: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    pledged_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    received_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="contributions")


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    pipeline_status: Mapped[PipelineStatus] = mapped_column(
        Enum(PipelineStatus), default=PipelineStatus.researching
    )
    estimated_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    actual_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pros: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cons: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="vendors")
    venue_comparison: Mapped[Optional["VenueComparison"]] = orm_relationship(
        back_populates="vendor", uselist=False
    )

    __table_args__ = (
        Index("ix_vendor_wedding_category_status", "wedding_id", "category", "pipeline_status"),
    )


class VenueComparison(Base):
    __tablename__ = "venue_comparisons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False, unique=True)
    ceremony_fee: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    reception_fee: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    per_person_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    min_guests: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_guests: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    distance_from_city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    parking: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    accommodation_on_site: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    outdoor_option: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    indoor_option: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    catering_included: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    alcohol_included: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    # Relationships
    vendor: Mapped["Vendor"] = orm_relationship(back_populates="venue_comparison")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    phase: Mapped[TaskPhase] = mapped_column(Enum(TaskPhase), nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus), default=TaskStatus.not_started
    )
    assigned_to: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wedding_members.id"), nullable=True
    )
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_template_task: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="tasks")
    dependencies: Mapped[list["TaskDependency"]] = orm_relationship(
        foreign_keys="TaskDependency.task_id",
        back_populates="task",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_task_wedding_phase_status", "wedding_id", "phase", "status"),
        Index("ix_task_wedding_due_date", "wedding_id", "due_date"),
    )


class TaskDependency(Base):
    __tablename__ = "task_dependencies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    depends_on_task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)

    # Relationships
    task: Mapped["Task"] = orm_relationship(foreign_keys=[task_id], back_populates="dependencies")
    depends_on: Mapped["Task"] = orm_relationship(foreign_keys=[depends_on_task_id])

    __table_args__ = (
        UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency"),
    )


class SeatingTable(Base):
    __tablename__ = "seating_tables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    table_type: Mapped[TableType] = mapped_column(
        Enum(TableType), default=TableType.round
    )
    position_x: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    position_y: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="seating_tables")
    seat_assignments: Mapped[list["SeatAssignment"]] = orm_relationship(
        back_populates="table", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("wedding_id", "name", name="uq_seating_table_name"),
        CheckConstraint("capacity > 0", name="ck_seating_table_capacity_positive"),
    )


class SeatAssignment(Base):
    __tablename__ = "seat_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guests.id"), nullable=False, unique=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("seating_tables.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    guest: Mapped["Guest"] = orm_relationship(back_populates="seat_assignment")
    table: Mapped["SeatingTable"] = orm_relationship(back_populates="seat_assignments")

    __table_args__ = (
        Index("ix_seat_assignment_table", "table_id"),
    )


class WeddingActivity(Base):
    __tablename__ = "wedding_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(ForeignKey("weddings.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    changes: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    wedding: Mapped["Wedding"] = orm_relationship(back_populates="activities")

    __table_args__ = (
        Index("ix_activity_wedding_created", "wedding_id", "created_at"),
    )
