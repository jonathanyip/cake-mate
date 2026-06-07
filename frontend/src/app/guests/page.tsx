"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Badge, Card, EmptyState, ErrorBanner, LoadingCard, PageHeader, PrimaryButton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { RequireWedding } from "@/components/protected-route";
import type { Guest, GuestCreateInput, GuestSummary, RSVPStatus } from "@/lib/types";

const defaultGuest: GuestCreateInput = {
  name: "",
  side: "Bride",
  head_count: 1,
  email: "",
  phone: "",
  invitation_status: "not_sent",
  rsvp_status: "pending",
};

export default function GuestsPage() {
  const { activeWeddingId } = useWedding();
  const [guests, setGuests] = useState<Guest[]>([]);
  const [summary, setSummary] = useState<GuestSummary>({});
  const [form, setForm] = useState<GuestCreateInput>(defaultGuest);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<RSVPStatus | "all">("all");
  const [sortBy, setSortBy] = useState<"name" | "side" | "head_count">("name");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadGuests = useCallback(async () => {
    if (!activeWeddingId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const [guestList, guestSummary] = await Promise.all([
        api.guests.list(activeWeddingId),
        api.guests.getSummary(activeWeddingId, "rsvp") as Promise<GuestSummary>,
      ]);
      setGuests(guestList);
      setSummary(guestSummary);
      setError(null);
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load guest list.");
    } finally {
      setLoading(false);
    }
  }, [activeWeddingId]);

  useEffect(() => {
    void loadGuests();
  }, [loadGuests]);

  const filteredGuests = useMemo(() => {
    return [...guests]
      .filter((guest) => (statusFilter === "all" ? true : guest.rsvp_status === statusFilter))
      .filter((guest) =>
        [guest.name, guest.email, guest.phone, guest.side]
          .filter(Boolean)
          .some((value) => value?.toLowerCase().includes(search.toLowerCase())),
      )
      .sort((left, right) => {
        if (sortBy === "head_count") {
          return right.head_count - left.head_count;
        }
        return String(left[sortBy]).localeCompare(String(right[sortBy]));
      });
  }, [guests, search, sortBy, statusFilter]);

  const submitGuest = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWeddingId) {
      return;
    }

    setSaving(true);
    try {
      await api.guests.create(activeWeddingId, {
        ...form,
        head_count: Number(form.head_count ?? 1),
      });
      setForm(defaultGuest);
      await loadGuests();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add guest.");
    } finally {
      setSaving(false);
    }
  };

  const updateRsvp = async (guestId: number, rsvp_status: RSVPStatus) => {
    if (!activeWeddingId) {
      return;
    }
    try {
      const updatedGuest = await api.guests.update(activeWeddingId, guestId, { rsvp_status });
      setGuests((current) => current.map((guest) => (guest.id === guestId ? updatedGuest : guest)));
      await loadGuests();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to update RSVP.");
    }
  };

  return (
    <RequireWedding>
    <div className="space-y-6">
      <PageHeader
        eyebrow="Guest List"
        title="Track RSVPs and guest details"
        description="Filter the list, sort by key details, and add new guests without leaving the dashboard."
      />

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="grid gap-4 md:grid-cols-4">
          <LoadingCard />
          <LoadingCard />
          <LoadingCard />
          <LoadingCard />
        </div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Card><p className="text-sm text-ink-500">Attending</p><p className="mt-2 text-3xl font-semibold">{summary.attending ?? 0}</p></Card>
            <Card><p className="text-sm text-ink-500">Pending</p><p className="mt-2 text-3xl font-semibold">{summary.pending ?? 0}</p></Card>
            <Card><p className="text-sm text-ink-500">Declined</p><p className="mt-2 text-3xl font-semibold">{summary.declined ?? 0}</p></Card>
            <Card><p className="text-sm text-ink-500">Total head count</p><p className="mt-2 text-3xl font-semibold">{summary.total_head_count ?? guests.reduce((sum, guest) => sum + guest.head_count, 0)}</p></Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.15fr,0.85fr]">
            <Card>
              <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
                <div>
                  <p className="text-sm font-medium text-ink-500">Guest table</p>
                  <h2 className="mt-1 text-xl font-semibold text-ink-950">Filterable list</h2>
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input className="rounded-2xl border border-ink-200 px-3 py-2 text-sm outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setSearch(event.target.value)} placeholder="Search guests" value={search} />
                  <select className="rounded-2xl border border-ink-200 px-3 py-2 text-sm outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setStatusFilter(event.target.value as RSVPStatus | "all")} value={statusFilter}>
                    <option value="all">All RSVP statuses</option>
                    <option value="pending">Pending</option>
                    <option value="attending">Attending</option>
                    <option value="declined">Declined</option>
                    <option value="not_sure">Not sure</option>
                  </select>
                  <select className="rounded-2xl border border-ink-200 px-3 py-2 text-sm outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setSortBy(event.target.value as "name" | "side" | "head_count")} value={sortBy}>
                    <option value="name">Sort by name</option>
                    <option value="side">Sort by side</option>
                    <option value="head_count">Sort by party size</option>
                  </select>
                </div>
              </div>

              {filteredGuests.length === 0 ? (
                <div className="mt-6"><EmptyState title="No guests yet" description="Add your first invitee to start tracking RSVPs, dietary needs, and seating." /></div>
              ) : (
                <div className="mt-4 overflow-x-auto">
                  <table className="min-w-full text-left text-sm">
                    <thead className="text-ink-500">
                      <tr>
                        <th className="px-3 py-3 font-medium">Name</th>
                        <th className="px-3 py-3 font-medium">Side</th>
                        <th className="px-3 py-3 font-medium">Count</th>
                        <th className="px-3 py-3 font-medium">RSVP</th>
                        <th className="px-3 py-3 font-medium">Contact</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredGuests.map((guest) => (
                        <tr key={guest.id} className="border-t border-ink-100 align-top">
                          <td className="px-3 py-3">
                            <p className="font-medium text-ink-950">{guest.name}</p>
                            <p className="mt-1 text-xs text-ink-500">{guest.address || "Address not added"}</p>
                          </td>
                          <td className="px-3 py-3 text-ink-600">{guest.side}</td>
                          <td className="px-3 py-3 text-ink-600">{guest.head_count}</td>
                          <td className="px-3 py-3">
                            <select className="rounded-full border border-ink-200 px-3 py-1.5 text-xs font-semibold text-ink-700" onChange={(event) => void updateRsvp(guest.id, event.target.value as RSVPStatus)} value={guest.rsvp_status}>
                              <option value="pending">Pending</option>
                              <option value="attending">Attending</option>
                              <option value="declined">Declined</option>
                              <option value="not_sure">Not sure</option>
                            </select>
                          </td>
                          <td className="px-3 py-3 text-ink-600">
                            <p>{guest.email || "No email"}</p>
                            <p className="mt-1 text-xs text-ink-500">{guest.phone || "No phone"}</p>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card>
              <p className="text-sm font-medium text-ink-500">Add guest</p>
              <h2 className="mt-1 text-xl font-semibold text-ink-950">Quick invite</h2>
              <form className="mt-4 space-y-4" onSubmit={submitGuest}>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="Guest or household name" required value={form.name} />
                <div className="grid gap-4 sm:grid-cols-2">
                  <input className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, side: event.target.value }))} placeholder="Bride, groom, partner A..." value={form.side} />
                  <input className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="1" onChange={(event) => setForm((current) => ({ ...current, head_count: Number(event.target.value) }))} type="number" value={form.head_count} />
                </div>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, email: event.target.value }))} placeholder="Email address" value={form.email ?? ""} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, phone: event.target.value }))} placeholder="Phone number" value={form.phone ?? ""} />
                <div className="grid gap-4 sm:grid-cols-2">
                  <select className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, invitation_status: event.target.value as GuestCreateInput["invitation_status"] }))} value={form.invitation_status}>
                    <option value="not_sent">Invitation not sent</option>
                    <option value="save_the_date_sent">Save the date sent</option>
                    <option value="invited">Invited</option>
                  </select>
                  <select className="rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, rsvp_status: event.target.value as RSVPStatus }))} value={form.rsvp_status}>
                    <option value="pending">Pending RSVP</option>
                    <option value="attending">Attending</option>
                    <option value="declined">Declined</option>
                    <option value="not_sure">Not sure</option>
                  </select>
                </div>
                <PrimaryButton className="w-full" disabled={saving} type="submit">{saving ? "Saving guest..." : "Add guest"}</PrimaryButton>
              </form>

              <div className="mt-6 rounded-2xl bg-ink-50 p-4 text-sm text-ink-600">
                <p className="font-medium text-ink-950">RSVP status legend</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Badge tone="success">Attending</Badge>
                  <Badge tone="warning">Pending</Badge>
                  <Badge tone="danger">Declined</Badge>
                </div>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
    </RequireWedding>
  );
}
