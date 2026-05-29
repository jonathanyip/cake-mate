export type WeddingStatus = "planning" | "completed" | "archived";
export type InvitationStatus = "not_sent" | "save_the_date_sent" | "invited";
export type RSVPStatus = "pending" | "attending" | "declined" | "not_sure";
export type PipelineStatus = "researching" | "contacted" | "quoted" | "booked" | "rejected";
export type TaskStatus = "not_started" | "in_progress" | "done" | "skipped";
export type TaskPhase = "12mo" | "10-11mo" | "8-9mo" | "6-7mo" | "4-5mo" | "2-3mo" | "1mo" | "wedding-day";
export type TableType = "round" | "rectangular" | "custom";

export interface WeddingModule {
  id: number;
  wedding_id: number;
  module_name: string;
  activated_at: string | null;
  display_order: number;
}

export interface Wedding {
  id: number;
  couple_name_1: string;
  couple_name_2: string;
  couple_side_1?: string;
  couple_side_2?: string;
  date: string | null;
  location?: string | null;
  currency: string;
  timezone?: string;
  total_budget: number | null;
  theme?: string | null;
  status: WeddingStatus;
  member_role?: string;
  member_count?: number;
  created_at?: string | null;
  updated_at?: string | null;
  modules?: WeddingModule[];
}

export interface WeddingCreateInput {
  couple_name_1: string;
  couple_name_2: string;
  date?: string | null;
  total_budget?: number | null;
  location?: string | null;
  currency?: string;
  timezone?: string;
  theme?: string | null;
}

export interface WeddingUpdateInput extends Partial<WeddingCreateInput> {
  couple_side_1?: string;
  couple_side_2?: string;
  status?: WeddingStatus;
}

export interface WeddingOverview {
  wedding_id: number;
  couple: string;
  date: string | null;
  status: WeddingStatus;
  days_until_wedding: number | null;
  planning_phase: string;
  modules: {
    tasks?: TaskSummary;
    guests?: GuestSummary;
    budget?: BudgetSummarySnapshot;
    vendors?: VendorSummary;
    seating?: SeatingSummary;
    enabled?: WeddingModule[];
  };
}

export interface WeddingContext {
  wedding: Wedding & {
    days_until_wedding?: number | null;
    planning_phase?: string;
  };
  progress: {
    tasks_completed: number;
    tasks_total: number;
    completion_percentage: number;
    overdue_tasks: number;
  };
  key_stats: {
    guests: GuestSummary;
    budget: BudgetSummarySnapshot;
    vendors: VendorSummary;
    tasks: TaskSummary;
  };
}

export interface GuestDietaryRestriction {
  id?: number;
  dietary_option_id?: number | null;
  custom_restriction?: string | null;
  name?: string;
}

export interface MealOption {
  id: number;
  wedding_id: number;
  name: string;
  description?: string | null;
  cost_per_person?: number | null;
}

export interface DietaryOption {
  id: number;
  wedding_id: number;
  name: string;
}

export interface Guest {
  id: number;
  wedding_id: number;
  name: string;
  side: string;
  head_count: number;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  invitation_status: InvitationStatus;
  rsvp_status: RSVPStatus;
  meal_choice?: MealOption | string | null;
  meal_choice_id?: number | null;
  notes?: string | null;
  extra?: Record<string, unknown> | null;
  dietary_restrictions?: GuestDietaryRestriction[] | string[];
  seat_assignment?: {
    assignment_id?: number;
    table_id: number;
    table_name?: string;
  } | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface GuestCreateInput {
  name: string;
  side: string;
  head_count?: number;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  invitation_status?: InvitationStatus;
  rsvp_status?: RSVPStatus;
  meal_choice_id?: number | null;
  notes?: string | null;
  dietary_restrictions?: Array<string | GuestDietaryRestriction>;
}

export interface GuestSummary {
  pending?: number;
  attending?: number;
  declined?: number;
  not_sure?: number;
  total_head_count?: number;
  invited?: number;
  total_guests?: number;
}

export interface BudgetCategorySummary {
  id: number;
  name: string;
  planned_amount: number;
  actual_total: number;
  paid_total: number;
  balance: number;
  remaining_to_pay: number;
  is_over_budget: boolean;
}

export interface BudgetExpense {
  id: number;
  wedding_id: number;
  item_name: string;
  category_id: number;
  category_name?: string;
  estimated_cost: number | null;
  actual_cost: number | null;
  due_date: string | null;
  vendor_id?: number | null;
  vendor_name?: string | null;
  notes?: string | null;
  amount_paid?: number;
  remaining_balance?: number;
  payment_status?: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface BudgetExpenseInput {
  item_name: string;
  category_id: number;
  estimated_cost?: number | null;
  actual_cost?: number | null;
  due_date?: string | null;
  vendor_id?: number | null;
  notes?: string | null;
}

export interface BudgetContribution {
  id: number;
  wedding_id: number;
  person_name: string;
  relationship?: string | null;
  pledged_amount: number;
  received_amount: number;
  remaining_amount: number;
  is_fully_received: boolean;
  notes?: string | null;
  created_at?: string | null;
}

export interface BudgetSummarySnapshot {
  total_budget?: number | null;
  planned?: number;
  estimated?: number;
  actual?: number;
  pledged_contributions?: number;
  received_contributions?: number;
  remaining_budget?: number;
  budget_remaining?: number;
}

export interface BudgetOverview {
  wedding_id: number;
  currency: string;
  total_budget: number;
  categories: BudgetCategorySummary[];
  totals: {
    planned_amount: number;
    actual_total: number;
    paid_total: number;
    balance: number;
    remaining_to_pay: number;
    budget_remaining: number;
  };
  over_budget_categories: BudgetCategorySummary[];
  has_over_budget_categories: boolean;
}

export interface Vendor {
  id: number;
  wedding_id: number;
  name: string;
  category: string;
  pipeline_status: PipelineStatus;
  estimated_cost?: number | null;
  actual_cost?: number | null;
  rating?: number | null;
  website?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  location?: string | null;
  capacity?: number | null;
  pros?: string | null;
  cons?: string | null;
  notes?: string | null;
  extra?: Record<string, unknown> | null;
  deleted_at?: string | null;
}

export interface VendorCreateInput {
  name: string;
  category: string;
  estimated_cost?: number | null;
  actual_cost?: number | null;
  rating?: number | null;
  website?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  location?: string | null;
  pros?: string | null;
  cons?: string | null;
  notes?: string | null;
}

export type VendorPipeline = Record<PipelineStatus, Vendor[]>;

export interface VendorSummary {
  total?: number;
  booked?: number;
  researching?: number;
  contacted?: number;
  quoted?: number;
  rejected?: number;
}

export interface TaskItem {
  id: number;
  wedding_id: number;
  title: string;
  description?: string | null;
  phase: TaskPhase;
  due_date: string | null;
  status: TaskStatus;
  assigned_to?: number | null;
  category?: string | null;
  is_template_task?: boolean;
  sort_order?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface TaskGroup {
  phase: TaskPhase;
  completed_tasks: number;
  total_tasks: number;
  tasks: TaskItem[];
}

export interface TaskSummary {
  completed?: number;
  total?: number;
  overdue?: number;
  completion_percentage?: number;
}

export interface TaskCreateInput {
  title: string;
  phase: TaskPhase;
  due_date?: string | null;
  description?: string | null;
  assigned_to?: number | null;
  category?: string | null;
}

export interface SeatingGuest {
  id: number;
  name: string;
  side: string;
  head_count: number;
  rsvp_status: RSVPStatus;
  meal_choice?: string | null;
  dietary_restrictions?: string[];
  notes?: string | null;
}

export interface SeatAssignment {
  assignment_id: number;
  table_id: number;
  guest: SeatingGuest;
  created_at?: string | null;
}

export interface SeatingTable {
  id: number;
  name: string;
  capacity: number;
  table_type: TableType;
  position_x?: number | null;
  position_y?: number | null;
  assigned_guest_count: number;
  assigned_seats: number;
  remaining_seats: number;
  guests: SeatAssignment[];
}

export interface SeatingSummary {
  total_seated?: number;
  total_attending?: number;
  tables_count?: number;
}

export interface SeatingChart {
  tables: SeatingTable[];
  summary: SeatingSummary;
}

export interface SeatingTableInput {
  name: string;
  capacity: number;
  table_type?: TableType;
  position_x?: number | null;
  position_y?: number | null;
}

export interface UnseatedGuestsResponse {
  guests: SeatingGuest[];
  summary: {
    total_unseated_guests: number;
    total_unseated_seats: number;
  };
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
}
