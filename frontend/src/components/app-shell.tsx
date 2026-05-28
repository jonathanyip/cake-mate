"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useWedding } from "@/components/wedding-provider";
import { classNames } from "@/lib/utils";

const navigation = [
  { href: "/", label: "Overview", icon: "🏠" },
  { href: "/settings", label: "Wedding Settings", icon: "💍" },
  { href: "/guests", label: "Guest List", icon: "👥" },
  { href: "/budget", label: "Budget Tracker", icon: "💸" },
  { href: "/vendors", label: "Vendor Management", icon: "🧁" },
  { href: "/checklist", label: "Checklist", icon: "✅" },
  { href: "/seating", label: "Seating Chart", icon: "🪑" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { activeWeddingId, weddings, setActiveWeddingId, token } = useWedding();

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_top,_rgba(236,72,153,0.12),_transparent_30%),_#fafafa] text-zinc-900">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col lg:flex-row">
        <aside className="border-b border-zinc-200 bg-white/90 px-5 py-6 backdrop-blur lg:sticky lg:top-0 lg:h-screen lg:w-72 lg:border-b-0 lg:border-r">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-rose-500 text-xl text-white shadow-lg shadow-rose-200">🎂</div>
            <div>
              <p className="text-lg font-semibold text-zinc-950">CakeMate</p>
              <p className="text-sm text-zinc-500">Wedding planner dashboard</p>
            </div>
          </div>

          <div className="mt-6 rounded-2xl border border-zinc-200 bg-zinc-50 p-4">
            <label className="text-xs font-semibold uppercase tracking-[0.18em] text-zinc-500">Active wedding</label>
            <select
              className="mt-2 w-full rounded-2xl border border-zinc-200 bg-white px-3 py-2 text-sm outline-none ring-rose-300 focus:ring"
              onChange={(event) => setActiveWeddingId(Number(event.target.value))}
              value={activeWeddingId ?? ""}
            >
              {weddings.length === 0 ? <option value="">No weddings yet</option> : null}
              {weddings.map((wedding) => (
                <option key={wedding.id} value={wedding.id}>
                  {wedding.couple_name_1} &amp; {wedding.couple_name_2}
                </option>
              ))}
            </select>
            <p className="mt-2 text-xs text-zinc-500">{token ? "Authenticated with the FastAPI backend" : "Add a token or use dev login in settings"}</p>
          </div>

          <nav className="mt-6 space-y-1">
            {navigation.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  className={classNames(
                    "flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-medium transition",
                    active ? "bg-rose-50 text-rose-700" : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950",
                  )}
                  href={item.href}
                >
                  <span>{item.icon}</span>
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </aside>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-5xl flex-col gap-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
