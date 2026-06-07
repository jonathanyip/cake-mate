import type {
  AuthTokenResponse,
  BudgetContribution,
  BudgetExpense,
  BudgetExpenseInput,
  BudgetOverview,
  Guest,
  GuestCreateInput,
  GuestSummary,
  SeatingChart,
  SeatingTable,
  SeatingTableInput,
  TaskCreateInput,
  TaskGroup,
  TaskItem,
  TaskStatus,
  UnseatedGuestsResponse,
  Vendor,
  VendorCreateInput,
  VendorPipeline,
  Wedding,
  WeddingContext,
  WeddingCreateInput,
  WeddingOverview,
  WeddingUpdateInput,
} from "./types";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const AUTH_TOKEN_KEY = "cakemate_auth_token";

export class ApiError extends Error {
  status: number;
  payload?: unknown;

  constructor(message: string, status = 500, payload?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

const isBrowser = typeof window !== "undefined";

export function getAuthToken() {
  return isBrowser ? window.localStorage.getItem(AUTH_TOKEN_KEY) : null;
}

export function setAuthToken(token: string) {
  if (isBrowser) {
    window.localStorage.setItem(AUTH_TOKEN_KEY, token);
  }
}

export function clearAuthToken() {
  if (isBrowser) {
    window.localStorage.removeItem(AUTH_TOKEN_KEY);
  }
}

function toUrl(path: string) {
  return path.startsWith("http") ? path : new URL(path, API_BASE_URL).toString();
}

function buildQuery(params?: Record<string, string | number | boolean | null | undefined>) {
  if (!params) {
    return "";
  }

  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });

  const query = search.toString();
  return query ? `?${query}` : "";
}

async function parseResponse(response: Response) {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return response.json();
  }
  const text = await response.text();
  return text || null;
}

async function request<T>(paths: string[], init: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  let lastError: ApiError | null = null;

  for (const path of paths) {
    try {
      const response = await fetch(toUrl(path), {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: "Bearer " + token } : {}),
          ...(init.headers ?? {}),
        },
      });

      const payload = await parseResponse(response).catch(() => null);
      if (response.ok) {
        return payload as T;
      }

      const message =
        (payload as { detail?: string; message?: string } | null)?.detail ??
        (payload as { detail?: string; message?: string } | null)?.message ??
        `Request failed with status ${response.status}`;

      lastError = new ApiError(message, response.status, payload);
      if (response.status !== 404 || path === paths[paths.length - 1]) {
        throw lastError;
      }
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }
      lastError = new ApiError(
        error instanceof Error ? error.message : "Unable to reach CakeMate API",
        0,
      );
      if (path === paths[paths.length - 1]) {
        throw lastError;
      }
    }
  }

  throw lastError ?? new ApiError("Request failed");
}

function getPaths(...paths: string[]) {
  return paths;
}

export const api = {
  health: () => request<{ status: string; service: string }>(getPaths("/api/health")),
  auth: {
    devLogin: () =>
      request<AuthTokenResponse>(getPaths("/api/auth/dev-login"), {
        method: "POST",
      }),
  },
  weddings: {
    list: () => request<Wedding[]>(getPaths("/api/weddings", "/api/wedding")),
    create: (payload: WeddingCreateInput) =>
      request<Wedding>(getPaths("/api/weddings", "/api/wedding"), {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    get: (weddingId: number) =>
      request<Wedding>(getPaths(`/api/weddings/${weddingId}`, `/api/wedding/${weddingId}`)),
    update: (weddingId: number, payload: WeddingUpdateInput) =>
      request<Wedding>(
        getPaths(`/api/weddings/${weddingId}`, `/api/wedding/${weddingId}`),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    getOverview: (weddingId: number) =>
      request<WeddingOverview>(
        getPaths(
          `/api/weddings/${weddingId}/overview`,
          `/api/wedding/${weddingId}/overview`,
          `/api/weddings/${weddingId}/planning-overview`,
          `/api/wedding/${weddingId}/planning-overview`,
        ),
      ),
    getContext: (weddingId: number) =>
      request<WeddingContext>(
        getPaths(
          `/api/weddings/${weddingId}/context`,
          `/api/wedding/${weddingId}/context`,
          `/api/weddings/${weddingId}/summary`,
        ),
      ),
  },
  guests: {
    list: (weddingId: number, filters?: Record<string, string | number | boolean | null | undefined>) =>
      request<Guest[]>(
        getPaths(
          `/api/weddings/${weddingId}/guests${buildQuery(filters)}`,
          `/api/wedding/${weddingId}/guests${buildQuery(filters)}`,
        ),
      ),
    create: (weddingId: number, payload: GuestCreateInput) =>
      request<Guest>(getPaths(`/api/weddings/${weddingId}/guests`, `/api/wedding/${weddingId}/guests`), {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    bulkCreate: (weddingId: number, payload: GuestCreateInput[]) =>
      request<Guest[]>(
        getPaths(`/api/weddings/${weddingId}/guests/bulk`, `/api/wedding/${weddingId}/guests/bulk`),
        {
          method: "POST",
          body: JSON.stringify({ guests: payload }),
        },
      ),
    get: (weddingId: number, guestId: number) =>
      request<Guest>(
        getPaths(`/api/weddings/${weddingId}/guests/${guestId}`, `/api/wedding/${weddingId}/guests/${guestId}`),
      ),
    update: (weddingId: number, guestId: number, payload: Partial<GuestCreateInput>) =>
      request<Guest>(
        getPaths(`/api/weddings/${weddingId}/guests/${guestId}`, `/api/wedding/${weddingId}/guests/${guestId}`),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    remove: (weddingId: number, guestId: number) =>
      request<{ id: number; deleted_at?: string }>(
        getPaths(`/api/weddings/${weddingId}/guests/${guestId}`, `/api/wedding/${weddingId}/guests/${guestId}`),
        {
          method: "DELETE",
        },
      ),
    getSummary: (weddingId: number, summaryType: "rsvp" | "meals" | "dietary") =>
      request<GuestSummary | Record<string, unknown>>(
        getPaths(
          `/api/weddings/${weddingId}/guests/summary/${summaryType}`,
          `/api/wedding/${weddingId}/guests/summary/${summaryType}`,
        ),
      ),
    getMealOptions: (weddingId: number) =>
      request<Array<{ id: number; name: string }>>(
        getPaths(`/api/weddings/${weddingId}/meal-options`, `/api/wedding/${weddingId}/meal-options`),
      ),
    getDietaryOptions: (weddingId: number) =>
      request<Array<{ id: number; name: string }>>(
        getPaths(
          `/api/weddings/${weddingId}/dietary-options`,
          `/api/wedding/${weddingId}/dietary-options`,
        ),
      ),
  },
  budget: {
    getOverview: (weddingId: number) =>
      request<BudgetOverview>(
        getPaths(`/api/weddings/${weddingId}/budget`, `/api/wedding/${weddingId}/budget`),
      ),
    addDefaultCategories: (weddingId: number) =>
      request<Array<{ id: number; name: string; planned_amount: number | null; display_order: number }>>(
        getPaths(
          `/api/weddings/${weddingId}/budget/default-categories`,
          `/api/wedding/${weddingId}/budget/default-categories`,
        ),
        { method: "POST" },
      ),
    getExpenses: (weddingId: number, categoryId?: number) =>
      request<BudgetExpense[]>(
        getPaths(
          `/api/weddings/${weddingId}/expenses${buildQuery({ category_id: categoryId })}`,
          `/api/wedding/${weddingId}/expenses${buildQuery({ category_id: categoryId })}`,
        ),
      ),
    createExpense: (weddingId: number, payload: BudgetExpenseInput) =>
      request<BudgetExpense>(
        getPaths(`/api/weddings/${weddingId}/expenses`, `/api/wedding/${weddingId}/expenses`),
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    updateExpense: (weddingId: number, expenseId: number, payload: Partial<BudgetExpenseInput>) =>
      request<BudgetExpense>(
        getPaths(
          `/api/weddings/${weddingId}/expenses/${expenseId}`,
          `/api/wedding/${weddingId}/expenses/${expenseId}`,
        ),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    removeExpense: (weddingId: number, expenseId: number) =>
      request<{ id: number; deleted?: boolean }>(
        getPaths(
          `/api/weddings/${weddingId}/expenses/${expenseId}`,
          `/api/wedding/${weddingId}/expenses/${expenseId}`,
        ),
        { method: "DELETE" },
      ),
    recordPayment: (
      weddingId: number,
      expenseId: number,
      payload: { amount: number; date: string; method?: string; notes?: string },
    ) =>
      request<BudgetExpense>(
        getPaths(
          `/api/weddings/${weddingId}/expenses/${expenseId}/payments`,
          `/api/wedding/${weddingId}/expenses/${expenseId}/payments`,
        ),
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    getPaymentSchedule: (weddingId: number) =>
      request<BudgetExpense[]>(
        getPaths(
          `/api/weddings/${weddingId}/payment-schedule`,
          `/api/wedding/${weddingId}/payment-schedule`,
        ),
      ),
    getContributions: (weddingId: number) =>
      request<{ wedding_id: number; contributions: BudgetContribution[]; totals: Record<string, number> }>(
        getPaths(
          `/api/weddings/${weddingId}/contributions`,
          `/api/wedding/${weddingId}/contributions`,
        ),
      ),
  },
  vendors: {
    getPipeline: (weddingId: number, category?: string) =>
      request<VendorPipeline>(
        getPaths(
          `/api/weddings/${weddingId}/vendors${buildQuery({ category })}`,
          `/api/wedding/${weddingId}/vendors${buildQuery({ category })}`,
        ),
      ),
    create: (weddingId: number, payload: VendorCreateInput) =>
      request<Vendor>(getPaths(`/api/weddings/${weddingId}/vendors`, `/api/wedding/${weddingId}/vendors`), {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    get: (weddingId: number, vendorId: number) =>
      request<Vendor>(
        getPaths(`/api/weddings/${weddingId}/vendors/${vendorId}`, `/api/wedding/${weddingId}/vendors/${vendorId}`),
      ),
    update: (weddingId: number, vendorId: number, payload: Partial<VendorCreateInput> & { pipeline_status?: string }) =>
      request<Vendor>(
        getPaths(`/api/weddings/${weddingId}/vendors/${vendorId}`, `/api/wedding/${weddingId}/vendors/${vendorId}`),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    remove: (weddingId: number, vendorId: number) =>
      request<Vendor>(
        getPaths(`/api/weddings/${weddingId}/vendors/${vendorId}`, `/api/wedding/${weddingId}/vendors/${vendorId}`),
        {
          method: "DELETE",
        },
      ),
    book: (weddingId: number, vendorId: number) =>
      request<Vendor>(
        getPaths(
          `/api/weddings/${weddingId}/vendors/${vendorId}/book`,
          `/api/wedding/${weddingId}/vendors/${vendorId}/book`,
        ),
        {
          method: "POST",
        },
      ),
  },
  tasks: {
    getChecklist: (weddingId: number, phase?: string) =>
      request<TaskGroup[]>(
        getPaths(
          `/api/weddings/${weddingId}/tasks${buildQuery({ phase })}`,
          `/api/wedding/${weddingId}/tasks${buildQuery({ phase })}`,
          `/api/weddings/${weddingId}/checklist${buildQuery({ phase })}`,
          `/api/wedding/${weddingId}/checklist${buildQuery({ phase })}`,
        ),
      ),
    create: (weddingId: number, payload: TaskCreateInput) =>
      request<TaskItem>(getPaths(`/api/weddings/${weddingId}/tasks`, `/api/wedding/${weddingId}/tasks`), {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    applyTemplate: (weddingId: number, weddingDate?: string | null) =>
      request<{ created_count: number; tasks: TaskItem[] }>(
        getPaths(
          `/api/weddings/${weddingId}/tasks/template`,
          `/api/wedding/${weddingId}/tasks/template`,
        ),
        {
          method: "POST",
          body: JSON.stringify({ wedding_date: weddingDate ?? null }),
        },
      ),
    update: (weddingId: number, taskId: number, payload: Partial<TaskCreateInput>) =>
      request<TaskItem>(
        getPaths(`/api/weddings/${weddingId}/tasks/${taskId}`, `/api/wedding/${weddingId}/tasks/${taskId}`),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    updateStatus: (weddingId: number, taskId: number, status: TaskStatus) =>
      request<TaskItem>(
        getPaths(
          `/api/weddings/${weddingId}/tasks/${taskId}/status`,
          `/api/wedding/${weddingId}/tasks/${taskId}/status`,
        ),
        {
          method: "PATCH",
          body: JSON.stringify({ status }),
        },
      ),
    remove: (weddingId: number, taskId: number) =>
      request<{ id: number; deleted: boolean }>(
        getPaths(`/api/weddings/${weddingId}/tasks/${taskId}`, `/api/wedding/${weddingId}/tasks/${taskId}`),
        { method: "DELETE" },
      ),
    getUpcoming: (weddingId: number, days = 14) =>
      request<TaskItem[]>(
        getPaths(
          `/api/weddings/${weddingId}/tasks/upcoming${buildQuery({ days })}`,
          `/api/wedding/${weddingId}/tasks/upcoming${buildQuery({ days })}`,
        ),
      ),
  },
  seating: {
    getChart: (weddingId: number) =>
      request<SeatingChart>(
        getPaths(`/api/weddings/${weddingId}/seating`, `/api/wedding/${weddingId}/seating`),
      ),
    addTable: (weddingId: number, payload: SeatingTableInput) =>
      request<SeatingTable>(
        getPaths(`/api/weddings/${weddingId}/seating/tables`, `/api/wedding/${weddingId}/seating/tables`),
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    updateTable: (weddingId: number, tableId: number, payload: Partial<SeatingTableInput>) =>
      request<SeatingTable>(
        getPaths(
          `/api/weddings/${weddingId}/seating/tables/${tableId}`,
          `/api/wedding/${weddingId}/seating/tables/${tableId}`,
        ),
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        },
      ),
    removeTable: (weddingId: number, tableId: number) =>
      request<{ id: number; deleted: boolean }>(
        getPaths(
          `/api/weddings/${weddingId}/seating/tables/${tableId}`,
          `/api/wedding/${weddingId}/seating/tables/${tableId}`,
        ),
        { method: "DELETE" },
      ),
    getTable: (weddingId: number, tableId: number) =>
      request<{ table: SeatingTable; guests: unknown[]; dietary_mix: Record<string, number> }>(
        getPaths(
          `/api/weddings/${weddingId}/seating/tables/${tableId}`,
          `/api/wedding/${weddingId}/seating/tables/${tableId}`,
        ),
      ),
    assignSeat: (weddingId: number, payload: { guest_id: number; table_id: number }) =>
      request<unknown>(
        getPaths(
          `/api/weddings/${weddingId}/seating/assign`,
          `/api/wedding/${weddingId}/seating/assign`,
        ),
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    removeSeat: (weddingId: number, guestId: number) =>
      request<unknown>(
        getPaths(
          `/api/weddings/${weddingId}/seating/assign/${guestId}`,
          `/api/wedding/${weddingId}/seating/assign/${guestId}`,
        ),
        { method: "DELETE" },
      ),
    getUnseatedGuests: (weddingId: number) =>
      request<UnseatedGuestsResponse>(
        getPaths(
          `/api/weddings/${weddingId}/seating/unseated`,
          `/api/wedding/${weddingId}/seating/unseated`,
        ),
      ),
  },
};
