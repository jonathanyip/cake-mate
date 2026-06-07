"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, ErrorBanner, LoadingCard, PageHeader, PrimaryButton, ProgressBar } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { RequireWedding } from "@/components/protected-route";
import type { TaskCreateInput, TaskGroup, TaskPhase, TaskStatus } from "@/lib/types";
import { formatDate, titleCase } from "@/lib/utils";

const phases: TaskPhase[] = ["12mo", "10-11mo", "8-9mo", "6-7mo", "4-5mo", "2-3mo", "1mo", "wedding-day"];

export default function ChecklistPage() {
  const { activeWeddingId, activeWedding } = useWedding();
  const [groups, setGroups] = useState<TaskGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<TaskCreateInput>({ title: "", phase: "12mo", due_date: "", category: "planning", description: "" });

  const loadChecklist = useCallback(async () => {
    if (!activeWeddingId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const checklistGroups = await api.tasks.getChecklist(activeWeddingId);
      setGroups(checklistGroups);
      setError(null);
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load checklist.");
    } finally {
      setLoading(false);
    }
  }, [activeWeddingId]);

  useEffect(() => {
    void loadChecklist();
  }, [loadChecklist]);

  const overall = useMemo(() => {
    const completed = groups.reduce((sum, group) => sum + group.completed_tasks, 0);
    const total = groups.reduce((sum, group) => sum + group.total_tasks, 0);
    return { completed, total, percent: total ? Math.round((completed / total) * 100) : 0 };
  }, [groups]);

  const updateStatus = async (taskId: number, status: TaskStatus) => {
    if (!activeWeddingId) {
      return;
    }
    try {
      await api.tasks.updateStatus(activeWeddingId, taskId, status);
      await loadChecklist();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to update task.");
    }
  };

  const addTask = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWeddingId) {
      return;
    }
    setSaving(true);
    try {
      await api.tasks.create(activeWeddingId, { ...form, due_date: form.due_date || null });
      setForm({ title: "", phase: form.phase, due_date: "", category: "planning", description: "" });
      await loadChecklist();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add task.");
    } finally {
      setSaving(false);
    }
  };

  const seedChecklist = async () => {
    if (!activeWeddingId) {
      return;
    }
    setSeeding(true);
    try {
      await api.tasks.applyTemplate(activeWeddingId, activeWedding?.date ?? null);
      await loadChecklist();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load standard checklist.");
    } finally {
      setSeeding(false);
    }
  };

  return (
    <RequireWedding>
    <div className="space-y-6">
      <PageHeader
        eyebrow="Checklist"
        title="Phase-based planning timeline"
        description="Stay on top of every planning milestone with phase progress, status updates, and quick task capture."
      />

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <LoadingCard label="Loading checklist phases..." />
      ) : (
        <>
          {groups.length > 0 ? (
            <Card>
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="text-sm font-medium text-ink-500">Overall progress</p>
                  <h2 className="mt-1 text-xl font-semibold text-ink-950">{overall.completed} of {overall.total} tasks complete</h2>
                </div>
                <span className="rounded-full bg-[#C56A3C]/10 px-3 py-1 text-sm font-semibold text-[#a55a30]">{overall.percent}% complete</span>
              </div>
              <div className="mt-4"><ProgressBar value={overall.percent} /></div>
            </Card>
          ) : null}

          <div className="grid gap-6 lg:grid-cols-[1.2fr,0.8fr]">
            <div className="space-y-4">
              {groups.length === 0 ? (
                <Card>
                  <p className="text-sm font-medium text-ink-500">No checklist yet</p>
                  <h3 className="mt-1 text-lg font-semibold text-ink-950">Start your planning timeline</h3>
                  <p className="mt-2 text-sm text-ink-500">Load the standard phase-based checklist to populate every planning milestone, or add your own custom task using the form.</p>
                  <PrimaryButton className="mt-4" disabled={seeding} onClick={() => void seedChecklist()} type="button">
                    {seeding ? "Loading checklist..." : "Load standard checklist"}
                  </PrimaryButton>
                </Card>
              ) : (
                phases.map((phase) => {
                const group = groups.find((item) => item.phase === phase);
                if (!group) {
                  return null;
                }
                const percent = group.total_tasks ? Math.round((group.completed_tasks / group.total_tasks) * 100) : 0;
                return (
                  <Card key={phase}>
                    <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                      <div>
                        <p className="text-sm font-medium text-ink-500">{titleCase(phase)}</p>
                        <h3 className="mt-1 text-lg font-semibold text-ink-950">{group.completed_tasks} of {group.total_tasks} tasks done</h3>
                      </div>
                      <div className="w-full max-w-60">
                        <ProgressBar value={percent} />
                      </div>
                    </div>
                    <div className="mt-4 space-y-3">
                      {group.tasks.map((task) => (
                        <div key={task.id} className="flex flex-col gap-3 rounded-2xl border border-ink-200 p-4 md:flex-row md:items-center md:justify-between">
                          <div>
                            <p className="font-semibold text-ink-950">{task.title}</p>
                            <p className="mt-1 text-sm text-ink-500">{task.category || "planning"} · Due {formatDate(task.due_date)}</p>
                          </div>
                          <select className="rounded-full border border-ink-200 px-3 py-2 text-sm outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => void updateStatus(task.id, event.target.value as TaskStatus)} value={task.status}>
                            <option value="not_started">Not started</option>
                            <option value="in_progress">In progress</option>
                            <option value="done">Done</option>
                            <option value="skipped">Skipped</option>
                          </select>
                        </div>
                      ))}
                    </div>
                  </Card>
                );
                })
              )}
            </div>

            <Card>
              <p className="text-sm font-medium text-ink-500">Add task</p>
              <h2 className="mt-1 text-xl font-semibold text-ink-950">Custom planning item</h2>
              <form className="mt-4 space-y-4" onSubmit={addTask}>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} placeholder="Task title" required value={form.title} />
                <select className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, phase: event.target.value as TaskPhase }))} value={form.phase}>
                  {phases.map((phase) => <option key={phase} value={phase}>{titleCase(phase)}</option>)}
                </select>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, due_date: event.target.value }))} type="date" value={form.due_date ?? ""} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, category: event.target.value }))} placeholder="Category" value={form.category ?? ""} />
                <textarea className="min-h-24 w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))} placeholder="Notes or owner" value={form.description ?? ""} />
                <PrimaryButton className="w-full" disabled={saving} type="submit">{saving ? "Saving task..." : "Add task"}</PrimaryButton>
              </form>
            </Card>
          </div>
        </>
      )}
    </div>
    </RequireWedding>
  );
}