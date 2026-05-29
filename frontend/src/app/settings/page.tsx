"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useEffect, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, EmptyState, ErrorBanner, PageHeader, PrimaryButton, SecondaryButton } from "@/components/ui";
import { api, ApiError, API_BASE_URL } from "@/lib/api";

const defaultForm = {
  couple_name_1: "",
  couple_name_2: "",
  date: "",
  location: "",
  currency: "USD",
  timezone: "America/New_York",
  total_budget: "",
  theme: "",
};

export default function SettingsPage() {
  const { activeWedding, refreshWeddings, devLogin, saveToken, logout, token, error } = useWedding();
  const [form, setForm] = useState(defaultForm);
  const [tokenInput, setTokenInput] = useState(token ?? "");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  useEffect(() => {
    setTokenInput(token ?? "");
  }, [token]);

  useEffect(() => {
    if (activeWedding) {
      setForm({
        couple_name_1: activeWedding.couple_name_1,
        couple_name_2: activeWedding.couple_name_2,
        date: activeWedding.date ?? "",
        location: activeWedding.location ?? "",
        currency: activeWedding.currency || "USD",
        timezone: activeWedding.timezone ?? "America/New_York",
        total_budget: activeWedding.total_budget ? String(activeWedding.total_budget) : "",
        theme: activeWedding.theme ?? "",
      });
    }
  }, [activeWedding]);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    setConnectionError(null);

    const payload = {
      couple_name_1: form.couple_name_1,
      couple_name_2: form.couple_name_2,
      date: form.date || null,
      location: form.location || null,
      currency: form.currency,
      timezone: form.timezone,
      total_budget: form.total_budget ? Number(form.total_budget) : null,
      theme: form.theme || null,
    };

    try {
      if (activeWedding) {
        await api.weddings.update(activeWedding.id, payload);
        setMessage("Wedding settings updated.");
      } else {
        await api.weddings.create(payload);
        setMessage("Wedding created. Your dashboard is ready!");
      }
      await refreshWeddings();
    } catch (error) {
      setConnectionError(error instanceof ApiError ? error.message : "Unable to save wedding settings.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Wedding Settings"
        title="Setup and connection"
        description="Connect the dashboard to your FastAPI backend, sign in, and update the core wedding details that power every module."
      />

      {error ? <ErrorBanner message={error} /> : null}
      {connectionError ? <ErrorBanner message={connectionError} /> : null}
      {message ? <Card className="border-emerald-200 bg-emerald-50 text-sm text-emerald-700">{message}</Card> : null}

      <div className="grid gap-6 lg:grid-cols-[0.9fr,1.1fr]">
        <Card>
          <p className="text-sm font-medium text-zinc-500">API access</p>
          <h2 className="mt-1 text-xl font-semibold text-zinc-950">Backend connection</h2>
          <div className="mt-4 space-y-4 text-sm text-zinc-600">
            <div className="rounded-2xl bg-zinc-50 p-4">
              <p className="font-medium text-zinc-950">API URL</p>
              <p className="mt-1 break-all">{API_BASE_URL}</p>
            </div>
            <label className="block text-sm font-medium text-zinc-700">
              Access token
              <textarea
                className="mt-2 min-h-28 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring"
                onChange={(event) => setTokenInput(event.target.value)}
                placeholder="Paste a JWT from the FastAPI backend"
                value={tokenInput}
              />
            </label>
            <div className="flex flex-wrap gap-3">
              <PrimaryButton
                onClick={() => {
                  saveToken(tokenInput.trim());
                  setMessage("Token saved locally for API requests.");
                }}
                type="button"
              >
                Save token
              </PrimaryButton>
              <SecondaryButton
                onClick={async () => {
                  try {
                    await devLogin();
                    setMessage("Signed in with the dev login endpoint.");
                    setConnectionError(null);
                  } catch (error) {
                    setConnectionError(error instanceof ApiError ? error.message : "Dev login failed.");
                  }
                }}
                type="button"
              >
                Use dev login
              </SecondaryButton>
              <SecondaryButton
                onClick={() => {
                  logout();
                  setTokenInput("");
                  setMessage("Local session cleared.");
                }}
                type="button"
              >
                Clear session
              </SecondaryButton>
            </div>
          </div>
        </Card>

        <Card>
          <p className="text-sm font-medium text-zinc-500">Wedding profile</p>
          <h2 className="mt-1 text-xl font-semibold text-zinc-950">{activeWedding ? "Update your wedding" : "Create your first wedding"}</h2>
          <form className="mt-4 grid gap-4 md:grid-cols-2" onSubmit={handleSubmit}>
            <label className="text-sm font-medium text-zinc-700">
              Partner one
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, couple_name_1: event.target.value }))} required value={form.couple_name_1} />
            </label>
            <label className="text-sm font-medium text-zinc-700">
              Partner two
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, couple_name_2: event.target.value }))} required value={form.couple_name_2} />
            </label>
            <label className="text-sm font-medium text-zinc-700">
              Wedding date
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, date: event.target.value }))} type="date" value={form.date} />
            </label>
            <label className="text-sm font-medium text-zinc-700">
              Total budget
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="0" onChange={(event) => setForm((current) => ({ ...current, total_budget: event.target.value }))} placeholder="45000" type="number" value={form.total_budget} />
            </label>
            <label className="text-sm font-medium text-zinc-700 md:col-span-2">
              Location
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, location: event.target.value }))} placeholder="Venue or city" value={form.location} />
            </label>
            <label className="text-sm font-medium text-zinc-700">
              Currency
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, currency: event.target.value.toUpperCase() }))} value={form.currency} />
            </label>
            <label className="text-sm font-medium text-zinc-700">
              Timezone
              <input className="mt-2 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, timezone: event.target.value }))} value={form.timezone} />
            </label>
            <label className="text-sm font-medium text-zinc-700 md:col-span-2">
              Theme / vision
              <textarea className="mt-2 min-h-28 w-full rounded-2xl border border-zinc-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, theme: event.target.value }))} placeholder="Romantic garden party, black tie, modern blush palette..." value={form.theme} />
            </label>
            <div className="md:col-span-2 flex flex-wrap gap-3">
              <PrimaryButton disabled={saving} type="submit">{saving ? "Saving..." : activeWedding ? "Save changes" : "Create wedding"}</PrimaryButton>
              <SecondaryButton disabled={saving} onClick={() => setForm(activeWedding ? {
                couple_name_1: activeWedding.couple_name_1,
                couple_name_2: activeWedding.couple_name_2,
                date: activeWedding.date ?? "",
                location: activeWedding.location ?? "",
                currency: activeWedding.currency || "USD",
                timezone: activeWedding.timezone ?? "America/New_York",
                total_budget: activeWedding.total_budget ? String(activeWedding.total_budget) : "",
                theme: activeWedding.theme ?? "",
              } : defaultForm)} type="button">Reset</SecondaryButton>
            </div>
          </form>
        </Card>
      </div>

      {!activeWedding ? (
        <EmptyState title="No wedding selected yet" description="Create a wedding profile to unlock guests, budgets, vendors, checklist phases, and seating plans." />
      ) : null}
    </div>
  );
}
