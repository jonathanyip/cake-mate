"""Pydantic schemas for CakeMate API routes."""

from __future__ import annotations

from datetime import date as date_type, datetime as datetime_type
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.models import (
    InvitationStatus,
    PipelineStatus,
    RSVPStatus,
    TableType,
    TaskPhase,
    TaskStatus,
    WeddingStatus,
)


class RequestSchema(BaseModel):
    """Base request schema with strict field validation."""

    model_config = ConfigDict(extra="forbid")


class ResponseSchema(BaseModel):
    """Base response schema."""

    model_config = ConfigDict(extra="ignore")


class WeddingModuleResponse(ResponseSchema):
    id: int
    module_name: str
    display_order: int
    activated_at: datetime_type | None = None


class WeddingResponse(ResponseSchema):
    id: int
    couple_name_1: str
    couple_name_2: str
    couple_side_1: str
    couple_side_2: str
    date: date_type | None = None
    location: str | None = None
    currency: str
    timezone: str
    total_budget: Decimal | None = None
    theme: str | None = None
    status: WeddingStatus
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None
    member_role: str | None = None
    member_count: int | None = None
    modules: list[WeddingModuleResponse] = Field(default_factory=list)
    task_due_dates_recalculated: int | None = None


class WeddingCreateRequest(RequestSchema):
    couple_name_1: str
    couple_name_2: str
    couple_side_1: str | None = None
    couple_side_2: str | None = None
    date: date_type | None = None
    location: str | None = None
    currency: str | None = None
    timezone: str | None = None
    total_budget: Decimal | None = None
    theme: str | None = None
    status: WeddingStatus | None = None


class WeddingUpdateRequest(RequestSchema):
    couple_name_1: str | None = None
    couple_name_2: str | None = None
    couple_side_1: str | None = None
    couple_side_2: str | None = None
    date: date_type | None = None
    location: str | None = None
    currency: str | None = None
    timezone: str | None = None
    total_budget: Decimal | None = None
    theme: str | None = None
    status: WeddingStatus | None = None


class WeddingContextSummary(ResponseSchema):
    total: int | None = None
    completed: int | None = None
    pending: int | None = None
    overdue: int | None = None
    completion_percentage: float | None = None


class WeddingGuestStats(ResponseSchema):
    households: int
    headcount: int
    attending: int
    pending_rsvp: int
    invited: int


class WeddingBudgetStats(ResponseSchema):
    total_budget: Decimal | None = None
    planned: Decimal | None = None
    estimated: Decimal | None = None
    actual: Decimal | None = None
    pledged_contributions: Decimal | None = None
    received_contributions: Decimal | None = None
    remaining_budget: Decimal | None = None


class WeddingVendorStats(ResponseSchema):
    total: int
    booked: int
    quoted: int
    contacted: int


class WeddingSeatingStats(ResponseSchema):
    tables: int
    seated_guests: int
    unseated_guests: int


class WeddingContextWedding(ResponseSchema):
    id: int
    couple_name_1: str
    couple_name_2: str
    couple_side_1: str
    couple_side_2: str
    date: date_type | None = None
    location: str | None = None
    currency: str
    timezone: str
    total_budget: Decimal | None = None
    theme: str | None = None
    status: WeddingStatus
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None
    member_role: str
    days_until_wedding: int | None = None
    planning_phase: str | None = None


class WeddingContextProgress(ResponseSchema):
    tasks_completed: int
    tasks_total: int
    completion_percentage: float
    overdue_tasks: int


class WeddingContextKeyStats(ResponseSchema):
    guests: WeddingGuestStats
    budget: WeddingBudgetStats
    vendors: WeddingVendorStats
    tasks: WeddingContextSummary


class WeddingContextResponse(ResponseSchema):
    wedding: WeddingContextWedding
    progress: WeddingContextProgress
    key_stats: WeddingContextKeyStats


class PlanningOverviewModules(ResponseSchema):
    tasks: WeddingContextSummary
    guests: WeddingGuestStats
    budget: WeddingBudgetStats
    vendors: WeddingVendorStats
    seating: WeddingSeatingStats
    enabled: list[WeddingModuleResponse] = Field(default_factory=list)


class PlanningOverviewResponse(ResponseSchema):
    wedding_id: int
    couple: str
    date: date_type | None = None
    status: WeddingStatus
    days_until_wedding: int | None = None
    planning_phase: str | None = None
    modules: PlanningOverviewModules


class MealOptionResponse(ResponseSchema):
    id: int
    wedding_id: int
    name: str
    description: str | None = None
    cost_per_person: Decimal | None = None


class DietaryOptionResponse(ResponseSchema):
    id: int
    wedding_id: int
    name: str


class DietaryRestrictionInput(RequestSchema):
    dietary_option_id: int | None = None
    id: int | None = None
    custom_restriction: str | None = None
    name: str | None = None


class GuestDietaryRestrictionResponse(ResponseSchema):
    id: int
    dietary_option_id: int | None = None
    dietary_option: DietaryOptionResponse | None = None
    custom_restriction: str | None = None


class GuestSeatAssignmentResponse(ResponseSchema):
    id: int
    table_id: int
    table_name: str | None = None


class GuestResponse(ResponseSchema):
    id: int
    wedding_id: int
    name: str
    side: str
    head_count: int
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    invitation_status: InvitationStatus
    rsvp_status: RSVPStatus
    meal_choice_id: int | None = None
    meal_choice: MealOptionResponse | None = None
    dietary_restrictions: list[GuestDietaryRestrictionResponse] = Field(default_factory=list)
    notes: str | None = None
    extra: dict[str, Any] | None = None
    seat_assignment: GuestSeatAssignmentResponse | None = None
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None
    deleted_at: datetime_type | None = None


class GuestCreateRequest(RequestSchema):
    name: str
    side: str
    head_count: int = 1
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    notes: str | None = None


class GuestBulkItem(RequestSchema):
    name: str
    side: str
    head_count: int = 1
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    notes: str | None = None
    extra: dict[str, Any] | None = None
    invitation_status: InvitationStatus | None = None
    rsvp_status: RSVPStatus | None = None
    meal_choice_id: int | str | None = None
    meal_choice: int | str | None = None
    dietary_restrictions: list[int | str | DietaryRestrictionInput] | None = None


class GuestBulkCreateRequest(RequestSchema):
    guests: list[GuestBulkItem]


class GuestUpdateRequest(RequestSchema):
    name: str | None = None
    side: str | None = None
    head_count: int | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    notes: str | None = None
    extra: dict[str, Any] | None = None
    invitation_status: InvitationStatus | None = None
    rsvp_status: RSVPStatus | None = None
    meal_choice_id: int | str | None = None
    meal_choice: int | str | None = None
    dietary_restrictions: list[int | str | DietaryRestrictionInput] | None = None


class GuestDeleteResponse(ResponseSchema):
    id: int
    wedding_id: int
    deleted_at: datetime_type | None = None


class GuestRSVPSummaryResponse(ResponseSchema):
    pending: int
    attending: int
    declined: int
    not_sure: int
    total_head_count: int


class GuestMealSummaryResponse(ResponseSchema):
    choices: dict[str, int]
    without_choice: int


class GuestDietarySummaryResponse(ResponseSchema):
    restrictions: dict[str, int]


class MealOptionUpsertRequest(RequestSchema):
    id: int | None = None
    name: str
    description: str | None = None
    cost_per_person: Decimal | None = None


class MealOptionListUpdateRequest(RequestSchema):
    options: list[MealOptionUpsertRequest]


class DietaryOptionUpsertRequest(RequestSchema):
    id: int | None = None
    name: str


class DietaryOptionListUpdateRequest(RequestSchema):
    options: list[DietaryOptionUpsertRequest]


class GuestListQuery(RequestSchema):
    side: str | None = None
    rsvp_status: RSVPStatus | None = None
    invitation_status: InvitationStatus | None = None
    meal_choice: int | str | None = None
    has_dietary: bool | None = None


class BudgetCategoryOverviewResponse(ResponseSchema):
    id: int
    name: str
    planned_amount: Decimal
    actual_total: Decimal
    paid_total: Decimal
    balance: Decimal
    remaining_to_pay: Decimal
    is_over_budget: bool


class OverBudgetCategoryResponse(ResponseSchema):
    id: int
    name: str
    planned_amount: Decimal
    actual_total: Decimal
    balance: Decimal


class BudgetTotalsResponse(ResponseSchema):
    planned_amount: Decimal
    actual_total: Decimal
    paid_total: Decimal
    balance: Decimal
    remaining_to_pay: Decimal
    budget_remaining: Decimal


class BudgetOverviewResponse(ResponseSchema):
    wedding_id: int
    currency: str
    total_budget: Decimal
    categories: list[BudgetCategoryOverviewResponse]
    totals: BudgetTotalsResponse
    over_budget_categories: list[OverBudgetCategoryResponse]
    has_over_budget_categories: bool


class ExpenseResponse(ResponseSchema):
    id: int
    wedding_id: int
    item_name: str
    category_id: int
    category_name: str | None = None
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    due_date: date_type | None = None
    vendor_id: int | None = None
    vendor_name: str | None = None
    notes: str | None = None
    amount_paid: Decimal
    remaining_balance: Decimal
    payment_status: str
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None


class ExpenseCreateRequest(RequestSchema):
    item_name: str
    category_id: int
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    due_date: date_type | None = None
    vendor_id: int | None = None
    notes: str | None = None


class ExpenseUpdateRequest(RequestSchema):
    item_name: str | None = None
    category_id: int | None = None
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    due_date: date_type | None = None
    vendor_id: int | None = None
    notes: str | None = None


class PaymentCreateRequest(RequestSchema):
    amount: Decimal
    date: date_type
    method: str | None = None
    notes: str | None = None


class PaymentResponse(ResponseSchema):
    id: int
    expense_id: int
    amount: Decimal
    date: date_type
    method: str | None = None
    notes: str | None = None
    remaining_balance: Decimal
    payment_status: str
    created_at: datetime_type | None = None


class ContributionResponse(ResponseSchema):
    id: int
    wedding_id: int
    person_name: str
    relationship: str | None = None
    pledged_amount: Decimal
    received_amount: Decimal
    remaining_amount: Decimal
    is_fully_received: bool
    notes: str | None = None
    created_at: datetime_type | None = None


class ContributionsTotalsResponse(ResponseSchema):
    pledged_amount: Decimal
    received_amount: Decimal
    remaining_amount: Decimal


class ContributionsOverviewResponse(ResponseSchema):
    wedding_id: int
    contributions: list[ContributionResponse]
    totals: ContributionsTotalsResponse


class ContributionCreateRequest(RequestSchema):
    person_name: str
    pledged_amount: Decimal = Decimal("0")
    received_amount: Decimal = Decimal("0")
    relationship: str | None = None
    notes: str | None = None


class ContributionUpdateRequest(RequestSchema):
    person_name: str | None = None
    pledged_amount: Decimal | None = None
    received_amount: Decimal | None = None
    relationship: str | None = None
    notes: str | None = None


class VenueComparisonResponse(ResponseSchema):
    id: int
    vendor_id: int
    ceremony_fee: Decimal | None = None
    reception_fee: Decimal | None = None
    per_person_cost: Decimal | None = None
    min_guests: int | None = None
    max_guests: int | None = None
    distance_from_city: str | None = None
    parking: bool | None = None
    accommodation_on_site: bool | None = None
    outdoor_option: bool | None = None
    indoor_option: bool | None = None
    catering_included: bool | None = None
    alcohol_included: bool | None = None


class VendorResponse(ResponseSchema):
    id: int
    wedding_id: int
    name: str
    category: str
    pipeline_status: PipelineStatus
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    rating: int | None = None
    website: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    location: str | None = None
    capacity: int | None = None
    pros: str | None = None
    cons: str | None = None
    notes: str | None = None
    extra: dict[str, Any] | None = None
    deleted_at: datetime_type | None = None
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None
    venue_comparison: VenueComparisonResponse | None = None


class VendorCreateRequest(RequestSchema):
    name: str
    category: str
    website: str | None = None
    location: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    estimated_cost: Decimal | None = None
    rating: int | None = None
    pros: str | None = None
    cons: str | None = None
    notes: str | None = None


class VendorUpdateRequest(RequestSchema):
    name: str | None = None
    category: str | None = None
    website: str | None = None
    location: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    rating: int | None = None
    pros: str | None = None
    cons: str | None = None
    notes: str | None = None
    capacity: int | None = None
    extra: dict[str, Any] | None = None
    pipeline_status: PipelineStatus | None = None


class VendorPipelineResponse(ResponseSchema):
    researching: list[VendorResponse] = Field(default_factory=list)
    contacted: list[VendorResponse] = Field(default_factory=list)
    quoted: list[VendorResponse] = Field(default_factory=list)
    booked: list[VendorResponse] = Field(default_factory=list)
    rejected: list[VendorResponse] = Field(default_factory=list)


class VendorCompareResponse(ResponseSchema):
    category: str
    vendors: list[VendorResponse]


class BudgetCategoryResponse(ResponseSchema):
    id: int
    wedding_id: int
    name: str
    planned_amount: Decimal | None = None
    display_order: int


class VendorBookedExpenseResponse(ResponseSchema):
    id: int
    wedding_id: int
    item_name: str
    category_id: int
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    due_date: date_type | None = None
    vendor_id: int | None = None
    notes: str | None = None
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None


class BookVendorResponse(VendorResponse):
    expense_created: bool
    budget_expense: VendorBookedExpenseResponse
    budget_category: BudgetCategoryResponse


class TaskResponse(ResponseSchema):
    id: int
    wedding_id: int
    title: str
    description: str | None = None
    phase: TaskPhase
    due_date: date_type | None = None
    status: TaskStatus
    assigned_to: int | None = None
    category: str | None = None
    is_template_task: bool
    sort_order: int
    created_at: datetime_type | None = None
    updated_at: datetime_type | None = None


class ChecklistPhaseGroupResponse(ResponseSchema):
    phase: TaskPhase
    completed_tasks: int
    total_tasks: int
    tasks: list[TaskResponse]


class TaskCreateRequest(RequestSchema):
    title: str
    phase: TaskPhase
    due_date: date_type | None = None
    description: str | None = None
    assigned_to: int | None = None
    category: str | None = None


class TaskUpdateRequest(RequestSchema):
    title: str | None = None
    description: str | None = None
    due_date: date_type | None = None
    assigned_to: int | None = None
    category: str | None = None


class TaskStatusUpdateRequest(RequestSchema):
    status: TaskStatus


class TaskDeleteResponse(ResponseSchema):
    id: int
    deleted: bool


class TaskTimelineResponse(ResponseSchema):
    phase: TaskPhase
    completed_tasks: int
    total_tasks: int
    progress_percent: float


class ChecklistTemplateApplyRequest(RequestSchema):
    wedding_date: date_type | None = None


class ChecklistTemplateApplyResponse(ResponseSchema):
    created_count: int
    tasks: list[TaskResponse]


class SeatingGuestResponse(ResponseSchema):
    id: int
    name: str
    side: str
    head_count: int
    rsvp_status: RSVPStatus
    meal_choice: str | None = None
    dietary_restrictions: list[str] = Field(default_factory=list)
    notes: str | None = None


class SeatAssignmentSummaryResponse(ResponseSchema):
    assignment_id: int
    table_id: int
    guest: SeatingGuestResponse
    created_at: datetime_type | None = None


class SeatingTableResponse(ResponseSchema):
    id: int
    name: str
    capacity: int
    table_type: TableType
    position_x: int | None = None
    position_y: int | None = None
    assigned_guest_count: int | None = None
    assigned_seats: int | None = None
    remaining_seats: int | None = None
    guests: list[SeatAssignmentSummaryResponse] = Field(default_factory=list)


class SeatingChartSummaryResponse(ResponseSchema):
    total_seated: int
    total_attending: int
    tables_count: int


class SeatingChartResponse(ResponseSchema):
    tables: list[SeatingTableResponse]
    summary: SeatingChartSummaryResponse


class TableDetailsSummaryResponse(ResponseSchema):
    id: int
    name: str
    capacity: int
    table_type: TableType
    position_x: int | None = None
    position_y: int | None = None
    seated_count: int
    remaining_capacity: int


class TableDetailsResponse(ResponseSchema):
    table: TableDetailsSummaryResponse
    guests: list[SeatingGuestResponse]
    dietary_mix: dict[str, int]


class TableCreateRequest(RequestSchema):
    name: str
    capacity: int
    table_type: TableType = TableType.round
    position_x: int | None = None
    position_y: int | None = None


class TableUpdateRequest(RequestSchema):
    name: str | None = None
    capacity: int | None = None
    table_type: TableType | None = None
    position_x: int | None = None
    position_y: int | None = None


class AddTableResponse(ResponseSchema):
    table: SeatingTableResponse


class UpdateTableResponse(ResponseSchema):
    table: SeatingTableResponse


class RemoveTableSummaryResponse(ResponseSchema):
    id: int
    name: str
    capacity: int
    removed_assignments: int
    removed_seats: int


class RemoveTableResponse(ResponseSchema):
    deleted: bool
    table: RemoveTableSummaryResponse


class SeatAssignmentTableResponse(ResponseSchema):
    id: int
    name: str
    capacity: int
    remaining_seats: int | None = None


class AssignSeatPayloadResponse(ResponseSchema):
    id: int
    guest: SeatingGuestResponse
    table: SeatAssignmentTableResponse


class AssignSeatRequest(RequestSchema):
    guest_id: int
    table_id: int


class AssignSeatResponse(ResponseSchema):
    assignment: AssignSeatPayloadResponse


class RemoveSeatPayloadResponse(ResponseSchema):
    id: int
    guest: SeatingGuestResponse
    table: SeatAssignmentTableResponse


class RemoveSeatResponse(ResponseSchema):
    deleted: bool
    assignment: RemoveSeatPayloadResponse


class UnseatedGuestsSummaryResponse(ResponseSchema):
    total_unseated_guests: int
    total_unseated_seats: int


class UnseatedGuestsResponse(ResponseSchema):
    guests: list[SeatingGuestResponse]
    summary: UnseatedGuestsSummaryResponse


class SeatingSuggestionTableResponse(ResponseSchema):
    id: int
    name: str
    capacity: int
    table_type: TableType
    position_x: int | None = None
    position_y: int | None = None
    current_guests: list[SeatAssignmentSummaryResponse] = Field(default_factory=list)
    current_seated: int
    remaining_before_suggestion: int
    proposed_guests: list[SeatingGuestResponse] = Field(default_factory=list)
    proposed_seated: int
    remaining_after_suggestion: int


class SeatingSuggestionSummaryResponse(ResponseSchema):
    total_tables: int
    total_proposed_seated: int
    total_unassigned_seats: int


class SeatingSuggestionRequest(RequestSchema):
    strategy: Literal["by_side", "mixed"] = "by_side"


class SeatingSuggestionResponse(ResponseSchema):
    strategy: Literal["by_side", "mixed"]
    tables: list[SeatingSuggestionTableResponse]
    unassigned_guests: list[SeatingGuestResponse]
    summary: SeatingSuggestionSummaryResponse
