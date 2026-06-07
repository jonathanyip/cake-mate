"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useWedding } from "@/components/wedding-provider";
import { Card, EmptyState, ErrorBanner, LoadingCard, PageHeader, PrimaryButton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { RequireWedding } from "@/components/protected-route";
import type { PipelineStatus, Vendor, VendorCreateInput, VendorPipeline } from "@/lib/types";
import { formatCurrency, titleCase } from "@/lib/utils";

const columns: PipelineStatus[] = ["researching", "contacted", "quoted", "booked"];
const nextStatus: Partial<Record<PipelineStatus, PipelineStatus>> = {
  researching: "contacted",
  contacted: "quoted",
  quoted: "booked",
};

const emptyPipeline: VendorPipeline = {
  researching: [],
  contacted: [],
  quoted: [],
  booked: [],
  rejected: [],
};

const defaultVendor: VendorCreateInput = {
  name: "",
  category: "Venue",
  estimated_cost: null,
  contact_name: "",
  contact_email: "",
  notes: "",
};

export default function VendorsPage() {
  const { activeWedding, activeWeddingId } = useWedding();
  const [pipeline, setPipeline] = useState<VendorPipeline>(emptyPipeline);
  const [form, setForm] = useState<VendorCreateInput>(defaultVendor);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPipeline = useCallback(async () => {
    if (!activeWeddingId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const nextPipeline = await api.vendors.getPipeline(activeWeddingId);
      setPipeline({ ...emptyPipeline, ...nextPipeline });
      setError(null);
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to load vendor pipeline.");
    } finally {
      setLoading(false);
    }
  }, [activeWeddingId]);

  useEffect(() => {
    void loadPipeline();
  }, [loadPipeline]);

  const vendorCount = useMemo(
    () => Object.values(pipeline).reduce((total, vendors) => total + vendors.length, 0),
    [pipeline],
  );

  const addVendor = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWeddingId) {
      return;
    }

    setSaving(true);
    try {
      await api.vendors.create(activeWeddingId, {
        ...form,
        estimated_cost: form.estimated_cost ? Number(form.estimated_cost) : null,
      });
      setForm(defaultVendor);
      await loadPipeline();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to add vendor.");
    } finally {
      setSaving(false);
    }
  };

  const advanceVendor = async (vendor: Vendor) => {
    if (!activeWeddingId) {
      return;
    }

    const targetStatus = nextStatus[vendor.pipeline_status];
    if (!targetStatus) {
      return;
    }

    try {
      if (targetStatus === "booked") {
        await api.vendors.book(activeWeddingId, vendor.id);
      } else {
        await api.vendors.update(activeWeddingId, vendor.id, { pipeline_status: targetStatus });
      }
      await loadPipeline();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "Unable to update vendor.");
    }
  };

  return (
    <RequireWedding>
    <div className="space-y-6">
      <PageHeader
        eyebrow="Vendor Management"
        title="Move vendors through the pipeline"
        description="Track every vendor from early research to a signed booking, with cost visibility right on each card."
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
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-medium text-ink-500">Pipeline summary</p>
                <h2 className="mt-1 text-xl font-semibold text-ink-950">{vendorCount} active vendors</h2>
              </div>
              <div className="flex flex-wrap gap-2 text-sm text-ink-600">
                {columns.map((status) => (
                  <span key={status} className="rounded-full bg-ink-100 px-3 py-1 font-medium">
                    {titleCase(status)}: {pipeline[status]?.length ?? 0}
                  </span>
                ))}
              </div>
            </div>
          </Card>

          <div className="grid gap-6 xl:grid-cols-[1.25fr,0.75fr]">
            <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-4">
              {columns.map((status) => (
                <Card key={status} className="bg-ink-50/80">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-lg font-semibold text-ink-950">{titleCase(status)}</h3>
                    <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-ink-600">{pipeline[status]?.length ?? 0}</span>
                  </div>
                  <div className="mt-4 space-y-3">
                    {(pipeline[status] ?? []).length === 0 ? (
                      <p className="rounded-2xl border border-dashed border-ink-200 bg-white p-4 text-sm text-ink-500">No vendors here yet.</p>
                    ) : (
                      (pipeline[status] ?? []).map((vendor) => (
                        <div key={vendor.id} className="rounded-2xl border border-ink-200 bg-white p-4 shadow-sm">
                          <p className="font-semibold text-ink-950">{vendor.name}</p>
                          <p className="mt-1 text-sm text-ink-500">{vendor.category}</p>
                          <p className="mt-3 text-sm font-medium text-ink-700">{formatCurrency(vendor.actual_cost ?? vendor.estimated_cost ?? 0, activeWedding?.currency)}</p>
                          <p className="mt-1 text-xs text-ink-500">{vendor.contact_name || vendor.contact_email || "No contact details yet"}</p>
                          {nextStatus[vendor.pipeline_status] ? (
                            <PrimaryButton className="mt-4 w-full" onClick={() => void advanceVendor(vendor)} type="button">
                              Move to {titleCase(nextStatus[vendor.pipeline_status] ?? "")}
                            </PrimaryButton>
                          ) : null}
                        </div>
                      ))
                    )}
                  </div>
                </Card>
              ))}
            </div>

            <Card>
              <p className="text-sm font-medium text-ink-500">Add vendor</p>
              <h2 className="mt-1 text-xl font-semibold text-ink-950">Start researching</h2>
              <form className="mt-4 space-y-4" onSubmit={addVendor}>
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="Vendor name" required value={form.name} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, category: event.target.value }))} placeholder="Category" value={form.category} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" min="0" onChange={(event) => setForm((current) => ({ ...current, estimated_cost: Number(event.target.value) || null }))} placeholder="Estimated cost" type="number" value={form.estimated_cost ?? ""} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, contact_name: event.target.value }))} placeholder="Contact name" value={form.contact_name ?? ""} />
                <input className="w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, contact_email: event.target.value }))} placeholder="Contact email" value={form.contact_email ?? ""} />
                <textarea className="min-h-24 w-full rounded-2xl border border-ink-200 px-3 py-2 outline-none ring-[#C56A3C]/30 focus:ring" onChange={(event) => setForm((current) => ({ ...current, notes: event.target.value }))} placeholder="Notes, pros, quote highlights..." value={form.notes ?? ""} />
                <PrimaryButton className="w-full" disabled={saving} type="submit">{saving ? "Saving vendor..." : "Add vendor"}</PrimaryButton>
              </form>
            </Card>
          </div>

          {vendorCount === 0 ? <EmptyState title="No vendors yet" description="Add your first venue, photographer, or caterer to start building the vendor pipeline." /> : null}
        </>
      )}
    </div>
    </RequireWedding>
  );
}
