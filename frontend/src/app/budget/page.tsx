"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useCallback, useEffect, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, EmptyState, ErrorBanner, LoadingCard, PageHeader, PrimaryButton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { RequireWedding } from "@/components/protected-route";
import type { BudgetExpense, BudgetOverview } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

export default function BudgetPage() {
  const { activeWedding, activeWeddingId } = useWedding();
  const [overview, setOverview] = useState<BudgetOverview | null>(null);
  const [expenses, setExpenses] = useState<BudgetExpense[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [form, setForm] = useState({
    item_name: "",
    category_id: "",
    estimated_cost: "",
    actual_cost: "",
    due_date: "",
    notes: "",
  });

  const loadBudget = useCallback(async () => {
    if (!activeWeddingId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const [budgetOverview, budgetExpenses] = await Promise.all([
        api.budget.getOverview(activeWeddingId),
        api.budget.getExpenses(activeWeddingId),
      ]);
      setOverview(budgetOverview);
      setExpenses(budgetExpenses);
      setError(null);
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load budget.");
    } finally {
      setLoading(false);
    }
  }, [activeWeddingId]);

  useEffect(() => {
    void loadBudget();
  }, [loadBudget]);

  const addExpense = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWeddingId) {
      return;
    }

    setSaving(true);
    try {
      await api.budget.createExpense(activeWeddingId, {
        item_name: form.item_name,
        category_id: Number(form.category_id),
        estimated_cost: form.estimated_cost ? Number(form.estimated_cost) : null,
        actual_cost: form.actual_cost ? Number(form.actual_cost) : null,
        due_date: form.due_date || null,
        notes: form.notes || null,
      });
      setForm({ item_name: "", category_id: form.category_id, estimated_cost: "", actual_cost: "", due_date: "", notes: "" });
      await loadBudget();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add expense.");
    } finally {
      setSaving(false);
    }
  };

  const seedCategories = async () => {
    if (!activeWeddingId) {
      return;
    }
    setSeeding(true);
    try {
      await api.budget.addDefaultCategories(activeWeddingId);
      await loadBudget();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add starter categories.");
    } finally {
      setSeeding(false);
    }
  };

  return (
    <RequireWedding>
    <div className="space-y-6">
      <PageHeader
        eyebrow="Budget Tracker"
        title="Keep every dollar visible"
        description="See how much you’ve budgeted, how much is already committed, and add new expenses as quotes come in."
      />

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="grid gap-4 md:grid-cols-3">
          <LoadingCard />
          <LoadingCard />
          <LoadingCard />
        </div>
      ) : !overview ? (
        <EmptyState title="No budget data yet" description="Create a wedding and start adding expenses to unlock the budget tracker." />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Card><p className="text-sm text-ink-500">Total budget</p><p className="mt-2 text-3xl font-semibold">{formatCurrency(overview.total_budget, activeWedding?.currency)}</p></Card>
            <Card><p className="text-sm text-ink-500">Spent</p><p className="mt-2 text-3xl font-semibold">{formatCurrency(overview.totals.actual_total, activeWedding?.currency)}</p></Card>
            <Card><p className="text-sm text-ink-500">Remaining</p><p className="mt-2 text-3xl font-semibold">{formatCurrency(overview.totals.budget_remaining, activeWedding?.currency)}</p></Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.2fr,0.8fr]">
            <Card>
              <p className="text-sm font-medium text-ink-500">Category breakdown</p>
              <h2 className="mt-1 text-xl font-semibold text-ink-950">Planned vs actual</h2>
              {overview.categories.length === 0 ? (
                <div className="mt-4 rounded-2xl border border-dashed border-ink-200 p-6 text-center">
                  <p className="text-sm text-ink-500">No budget categories yet. Add the standard starter categories to begin tracking expenses.</p>
                  <PrimaryButton className="mt-4" disabled={seeding} onClick={() => void seedCategories()} type="button">
                    {seeding ? "Adding categories..." : "Add starter categories"}
                  </PrimaryButton>
                </div>
              ) : (
                <div className="mt-4 overflow-x-auto">
                  <table className="min-w-full text-left text-sm">
                    <thead className="text-ink-500">
                      <tr>
                        <th className="px-3 py-3 font-medium">Category</th>
                        <th className="px-3 py-3 font-medium">Planned</th>
                        <th className="px-3 py-3 font-medium">Actual</th>
                        <th className="px-3 py-3 font-medium">Remaining</th>
                      </tr>
                    </thead>
                    <tbody>
                      {overview.categories.map((category) => (
                        <tr key={category.id} className="border-t border-ink-100">
                          <td className="px-3 py-3 font-medium text-ink-950">{category.name}</td>
                          <td className="px-3 py-3 text-ink-600">{formatCurrency(category.planned_amount, activeWedding?.currency)}</td>
                          <td className="px-3 py-3 text-ink-600">{formatCurrency(category.actual_total, activeWedding?.currency)}</td>
                          <td className={`px-3 py-3 ${category.is_over_budget ? "text-[#C56A3C]" : "text-success"}`}>{formatCurrency(category.balance, activeWedding?.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card>
              <p className="text-sm font-medium text-ink-500">Add expense</p>
              <h2 className="mt-1 text-xl font-semibold text-ink-950">Quick capture</h2>
              <form className="mt-4 space-y-4" onSubmit={addExpense}>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, item_name: event.target.value }))} placeholder="Expense name" required value={form.item_name} />
                <select className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, category_id: event.target.value }))} required value={form.category_id}>
                  <option value="">Select a category</option>
                  {overview.categories.map((category) => (
                    <option key={category.id} value={category.id}>{category.name}</option>
                  ))}
                </select>
                <div className="grid gap-4 sm:grid-cols-2">
                  <input className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="0" onChange={(event) => setForm((current) => ({ ...current, estimated_cost: event.target.value }))} placeholder="Estimated cost" type="number" value={form.estimated_cost} />
                  <input className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="0" onChange={(event) => setForm((current) => ({ ...current, actual_cost: event.target.value }))} placeholder="Actual cost" type="number" value={form.actual_cost} />
                </div>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, due_date: event.target.value }))} type="date" value={form.due_date} />
                <textarea className="min-h-24 w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, notes: event.target.value }))} placeholder="Notes, deposit details, payment plan..." value={form.notes} />
                <PrimaryButton className="w-full" disabled={saving} type="submit">{saving ? "Saving expense..." : "Add expense"}</PrimaryButton>
              </form>
            </Card>
          </div>

          <Card>
            <p className="text-sm font-medium text-ink-500">Expense log</p>
            <h2 className="mt-1 text-xl font-semibold text-ink-950">Line items</h2>
            {expenses.length === 0 ? (
              <p className="mt-4 text-sm text-ink-500">No expenses recorded yet.</p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead className="text-ink-500">
                    <tr>
                      <th className="px-3 py-3 font-medium">Item</th>
                      <th className="px-3 py-3 font-medium">Category</th>
                      <th className="px-3 py-3 font-medium">Actual</th>
                      <th className="px-3 py-3 font-medium">Due date</th>
                      <th className="px-3 py-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {expenses.map((expense) => (
                      <tr key={expense.id} className="border-t border-ink-100">
                        <td className="px-3 py-3 font-medium text-ink-950">{expense.item_name}</td>
                        <td className="px-3 py-3 text-ink-600">{expense.category_name}</td>
                        <td className="px-3 py-3 text-ink-600">{formatCurrency(expense.actual_cost ?? expense.estimated_cost, activeWedding?.currency)}</td>
                        <td className="px-3 py-3 text-ink-600">{formatDate(expense.due_date)}</td>
                        <td className="px-3 py-3 text-ink-600">{expense.payment_status ?? "planned"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
    </RequireWedding>
  );
}
