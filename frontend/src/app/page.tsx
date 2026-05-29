"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, EmptyState, ErrorBanner, LoadingCard, PageHeader, ProgressBar, StatCard } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { TaskItem, WeddingContext, WeddingOverview } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

const placeholderActivity = [
  "Recent guest updates and RSVP changes will appear here.",
  "Vendor bookings and quote updates will show in a live activity feed.",
  "Budget payments and checklist completions are coming together in one timeline.",
];

export default function HomePage() {
  const { activeWedding, activeWeddingId, error: weddingError } = useWedding();
  const [overview, setOverview] = useState<WeddingOverview | null>(null);
  const [context, setContext] = useState<WeddingContext | null>(null);
  const [upcomingTasks, setUpcomingTasks] = useState<TaskItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeWeddingId) {
      setOverview(null);
      setContext(null);
      setUpcomingTasks([]);
      setLoading(false);
      return;
    }

    const loadOverview = async () => {
      setLoading(true);
      try {
        const [nextOverview, nextContext, nextTasks] = await Promise.all([
          api.weddings.getOverview(activeWeddingId),
          api.weddings.getContext(activeWeddingId),
          api.tasks.getUpcoming(activeWeddingId, 14),
        ]);
        setOverview(nextOverview);
        setContext(nextContext);
        setUpcomingTasks(nextTasks.slice(0, 5));
        setError(null);
      } catch (error) {
        setError(error instanceof ApiError ? error.message : "Unable to load dashboard overview.");
      } finally {
        setLoading(false);
      }
    };

    void loadOverview();
  }, [activeWeddingId]);

  const checklistProgress = useMemo(() => {
    const completed = context?.progress.tasks_completed ?? 0;
    const total = context?.progress.tasks_total ?? 0;
    return total ? Math.round((completed / total) * 100) : 0;
  }, [context]);

  if (!activeWedding) {
    return (
      <EmptyState
        title="Create your first wedding"
        description="Set up a wedding from Wedding Settings to unlock the full CakeMate dashboard."
        action={
          <Link
            className="inline-flex items-center justify-center rounded-full bg-[#C56A3C] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#a55a30]"
            href="/settings"
          >
            Go to settings
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Overview"
        title={`${activeWedding.couple_name_1} & ${activeWedding.couple_name_2}`}
        description={`Wedding date ${formatDate(activeWedding.date)} · ${overview?.days_until_wedding ?? context?.wedding.days_until_wedding ?? "—"} days to go`}
        action={
          <Link
            className="inline-flex items-center justify-center rounded-full bg-[#C56A3C] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#a55a30]"
            href="/settings"
          >
            Manage settings
          </Link>
        }
      />

      {weddingError ? <ErrorBanner message={weddingError} /> : null}
      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="grid gap-4 md:grid-cols-3">
          <LoadingCard />
          <LoadingCard />
          <LoadingCard />
        </div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <StatCard
              label="Budget remaining"
              value={formatCurrency(
                overview?.modules.budget?.remaining_budget ?? overview?.modules.budget?.budget_remaining ?? activeWedding.total_budget ?? 0,
                activeWedding.currency,
              )}
              hint={`${formatCurrency(overview?.modules.budget?.actual ?? overview?.modules.budget?.planned ?? 0, activeWedding.currency)} tracked so far`}
            />
            <StatCard
              label="Guest count"
              value={overview?.modules.guests?.total_head_count ?? context?.key_stats.guests.total_head_count ?? 0}
              hint={`${overview?.modules.guests?.attending ?? context?.key_stats.guests.attending ?? 0} attending`}
            />
            <StatCard
              label="Checklist progress"
              value={`${checklistProgress}%`}
              hint={`${context?.progress.tasks_completed ?? 0} of ${context?.progress.tasks_total ?? 0} tasks complete`}
            />
          </div>

          <Card>
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium text-zinc-500">Wedding snapshot</p>
                <h2 className="mt-1 text-xl font-semibold text-zinc-950">Planning health</h2>
              </div>
              <span className="rounded-full bg-[#C56A3C]/10 px-3 py-1 text-sm font-semibold text-[#a55a30]">{overview?.planning_phase ?? context?.wedding.planning_phase ?? "Planning"}</span>
            </div>
            <div className="mt-4 space-y-3">
              <ProgressBar value={checklistProgress} />
              <div className="grid gap-3 text-sm text-zinc-600 md:grid-cols-3">
                <div className="rounded-2xl bg-zinc-50 p-4">
                  <p className="font-medium text-zinc-950">Date</p>
                  <p className="mt-1">{formatDate(activeWedding.date)}</p>
                </div>
                <div className="rounded-2xl bg-zinc-50 p-4">
                  <p className="font-medium text-zinc-950">Location</p>
                  <p className="mt-1">{activeWedding.location || "Add your venue location"}</p>
                </div>
                <div className="rounded-2xl bg-zinc-50 p-4">
                  <p className="font-medium text-zinc-950">Theme</p>
                  <p className="mt-1">{activeWedding.theme || "Capture your wedding vision"}</p>
                </div>
              </div>
            </div>
          </Card>

          <div className="grid gap-6 lg:grid-cols-[1.4fr,1fr]">
            <Card>
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-medium text-zinc-500">Upcoming focus</p>
                  <h2 className="mt-1 text-xl font-semibold text-zinc-950">What’s next</h2>
                </div>
                <Link className="text-sm font-semibold text-[#C56A3C]" href="/checklist">
                  Open checklist
                </Link>
              </div>
              <div className="mt-4 space-y-3">
                {upcomingTasks.length === 0 ? (
                  <p className="text-sm text-zinc-500">No upcoming deadlines yet — you’re all caught up.</p>
                ) : (
                  upcomingTasks.map((task) => (
                    <div key={task.id} className="rounded-2xl border border-zinc-200 p-4">
                      <div className="flex items-start justify-between gap-4">
                        <div>
                          <p className="font-semibold text-zinc-950">{task.title}</p>
                          <p className="mt-1 text-sm text-zinc-500">{task.phase} · Due {formatDate(task.due_date)}</p>
                        </div>
                        <span className="rounded-full bg-zinc-100 px-2.5 py-1 text-xs font-semibold text-zinc-700">{task.status.replaceAll("_", " ")}</span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>

            <Card>
              <p className="text-sm font-medium text-zinc-500">Recent activity</p>
              <h2 className="mt-1 text-xl font-semibold text-zinc-950">Live feed</h2>
              <div className="mt-4 space-y-3">
                {placeholderActivity.map((item) => (
                  <div key={item} className="rounded-2xl bg-zinc-50 p-4 text-sm text-zinc-600">
                    {item}
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
