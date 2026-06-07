"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useCallback, useEffect, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, EmptyState, ErrorBanner, LoadingCard, PageHeader, PrimaryButton, ProgressBar } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { RequireWedding } from "@/components/protected-route";
import type { SeatingChart, SeatingGuest, TableType, UnseatedGuestsResponse } from "@/lib/types";

export default function SeatingPage() {
  const { activeWeddingId } = useWedding();
  const [chart, setChart] = useState<SeatingChart | null>(null);
  const [unseated, setUnseated] = useState<UnseatedGuestsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", capacity: 8, table_type: "round" as TableType });

  const loadSeating = useCallback(async () => {
    if (!activeWeddingId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const [nextChart, nextUnseated] = await Promise.all([
        api.seating.getChart(activeWeddingId),
        api.seating.getUnseatedGuests(activeWeddingId),
      ]);
      setChart(nextChart);
      setUnseated(nextUnseated);
      setError(null);
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load seating chart.");
    } finally {
      setLoading(false);
    }
  }, [activeWeddingId]);

  useEffect(() => {
    void loadSeating();
  }, [loadSeating]);

  const addTable = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWeddingId) {
      return;
    }
    setSaving(true);
    try {
      await api.seating.addTable(activeWeddingId, {
        name: form.name,
        capacity: Number(form.capacity),
        table_type: form.table_type,
      });
      setForm({ name: "", capacity: 8, table_type: "round" });
      await loadSeating();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add table.");
    } finally {
      setSaving(false);
    }
  };

  const assignGuest = async (guest: SeatingGuest, tableId: number) => {
    if (!activeWeddingId || !tableId) {
      return;
    }
    try {
      await api.seating.assignSeat(activeWeddingId, { guest_id: guest.id, table_id: tableId });
      await loadSeating();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to assign guest.");
    }
  };

  return (
    <RequireWedding>
    <div className="space-y-6">
      <PageHeader
        eyebrow="Seating Chart"
        title="Balance every table"
        description="Review table capacity, spot open seats quickly, and move unseated guests into place from the sidebar."
      />

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <LoadingCard label="Loading seating chart..." />
      ) : !chart ? (
        <EmptyState title="No seating chart yet" description="Add a few tables to start planning your layout." />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Card><p className="text-sm text-ink-500">Tables</p><p className="mt-2 text-3xl font-semibold">{chart.summary.tables_count ?? chart.tables.length}</p></Card>
            <Card><p className="text-sm text-ink-500">Guests seated</p><p className="mt-2 text-3xl font-semibold">{chart.summary.total_seated ?? 0}</p></Card>
            <Card><p className="text-sm text-ink-500">Guests still unseated</p><p className="mt-2 text-3xl font-semibold">{unseated?.summary.total_unseated_seats ?? 0}</p></Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-[1.1fr,0.9fr]">
            <div className="space-y-4">
              {chart.tables.length === 0 ? (
                <EmptyState title="No tables added yet" description="Create a table to begin placing guests." />
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {chart.tables.map((table) => {
                    const percent = table.capacity ? Math.round((table.assigned_seats / table.capacity) * 100) : 0;
                    return (
                      <Card key={table.id}>
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <p className="text-sm font-medium text-ink-500">{table.table_type} table</p>
                            <h2 className="mt-1 text-lg font-semibold text-ink-950">{table.name}</h2>
                          </div>
                          <span className="rounded-full bg-ink-100 px-3 py-1 text-xs font-semibold text-ink-700">{table.assigned_seats}/{table.capacity}</span>
                        </div>
                        <div className="mt-4 space-y-3">
                          <ProgressBar value={percent} />
                          <p className="text-sm text-ink-500">{table.remaining_seats} seats remaining</p>
                          <div className="space-y-2">
                            {table.guests.length === 0 ? (
                              <p className="rounded-2xl bg-ink-50 p-3 text-sm text-ink-500">No one seated here yet.</p>
                            ) : (
                              table.guests.map((assignment) => (
                                <div key={assignment.assignment_id} className="rounded-2xl bg-ink-50 p-3 text-sm text-ink-700">
                                  <p className="font-medium text-ink-950">{assignment.guest.name}</p>
                                  <p className="mt-1 text-xs text-ink-500">{assignment.guest.side} · Party of {assignment.guest.head_count}</p>
                                </div>
                              ))
                            )}
                          </div>
                        </div>
                      </Card>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="space-y-6">
              <Card>
                <p className="text-sm font-medium text-ink-500">Add table</p>
                <h2 className="mt-1 text-xl font-semibold text-ink-950">Create table layout</h2>
                <form className="mt-4 space-y-4" onSubmit={addTable}>
                  <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="Table name" required value={form.name} />
                  <div className="grid gap-4 sm:grid-cols-2">
                    <input className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="1" onChange={(event) => setForm((current) => ({ ...current, capacity: Number(event.target.value) }))} type="number" value={form.capacity} />
                    <select className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, table_type: event.target.value as TableType }))} value={form.table_type}>
                      <option value="round">Round</option>
                      <option value="rectangular">Rectangular</option>
                      <option value="custom">Custom</option>
                    </select>
                  </div>
                  <PrimaryButton className="w-full" disabled={saving} type="submit">{saving ? "Saving table..." : "Add table"}</PrimaryButton>
                </form>
              </Card>

              <Card>
                <p className="text-sm font-medium text-ink-500">Unseated guests</p>
                <h2 className="mt-1 text-xl font-semibold text-ink-950">Assign from sidebar</h2>
                <div className="mt-4 space-y-3">
                  {unseated?.guests.length ? (
                    unseated.guests.map((guest) => (
                      <div key={guest.id} className="rounded-2xl border border-ink-200 p-4">
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <p className="font-semibold text-ink-950">{guest.name}</p>
                            <p className="mt-1 text-sm text-ink-500">{guest.side} · Party of {guest.head_count}</p>
                          </div>
                          <select className="rounded-2xl border border-ink-200 px-3 py-2 text-sm outline-none ring-[#C56A3C]/30 focus:ring" defaultValue="" onChange={(event) => void assignGuest(guest, Number(event.target.value))}>
                            <option value="">Seat at...</option>
                            {chart.tables
                              .filter((table) => table.remaining_seats >= guest.head_count)
                              .map((table) => (
                                <option key={table.id} value={table.id}>{table.name}</option>
                              ))}
                          </select>
                        </div>
                      </div>
                    ))
                  ) : (
                    <p className="rounded-2xl bg-ink-50 p-4 text-sm text-ink-500">Everyone attending has a seat. Nice work!</p>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
    </RequireWedding>
  );
}