import Link from "next/link";
import type { ReactNode } from "react";
import { classNames } from "@/lib/utils";

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 rounded-3xl border border-[#F3E9D8] bg-white p-6 shadow-sm md:flex-row md:items-start md:justify-between">
      <div>
        {eyebrow ? <p className="text-sm font-semibold uppercase tracking-[0.2em] text-[#C56A3C]">{eyebrow}</p> : null}
        <h1 className="mt-2 text-3xl font-semibold text-zinc-950">{title}</h1>
        {description ? <p className="mt-2 max-w-2xl text-sm text-zinc-600">{description}</p> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={classNames("rounded-3xl border border-zinc-200 bg-white p-5 shadow-sm", className)}>{children}</div>;
}

export function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card>
      <p className="text-sm font-medium text-zinc-500">{label}</p>
      <p className="mt-3 text-3xl font-semibold text-zinc-950">{value}</p>
      {hint ? <p className="mt-2 text-sm text-zinc-500">{hint}</p> : null}
    </Card>
  );
}

export function ProgressBar({ value }: { value: number }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-[#F3E9D8]">
      <div className="h-full rounded-full bg-[#C56A3C] transition-all" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Badge({ children, tone = "default" }: { children: ReactNode; tone?: "default" | "success" | "warning" | "danger" }) {
  const tones = {
    default: "bg-zinc-100 text-zinc-700",
    success: "bg-emerald-100 text-emerald-700",
    warning: "bg-amber-100 text-amber-700",
    danger: "bg-[#F3E9D8] text-[#a55a30]",
  } as const;

  return <span className={classNames("inline-flex rounded-full px-2.5 py-1 text-xs font-semibold", tones[tone])}>{children}</span>;
}

export function ErrorBanner({ message }: { message: string }) {
  return <div className="rounded-2xl border border-[#C56A3C]/20 bg-[#C56A3C]/10 px-4 py-3 text-sm text-[#a55a30]">{message}</div>;
}

export function EmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return (
    <Card className="border-dashed text-center">
      <h3 className="text-lg font-semibold text-zinc-950">{title}</h3>
      <p className="mt-2 text-sm text-zinc-500">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </Card>
  );
}

export function PrimaryButton({
  children,
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={classNames(
        "inline-flex items-center justify-center rounded-full bg-[#C56A3C] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#a55a30] disabled:cursor-not-allowed disabled:opacity-60",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function SecondaryButton({
  children,
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={classNames(
        "inline-flex items-center justify-center rounded-full border border-zinc-300 bg-white px-4 py-2 text-sm font-semibold text-zinc-700 transition hover:border-[#C56A3C]/30 hover:text-[#C56A3C] disabled:cursor-not-allowed disabled:opacity-60",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function LoadingCard({ label = "Loading CakeMate dashboard..." }: { label?: string }) {
  return <Card className="animate-pulse text-sm text-zinc-500">{label}</Card>;
}

export function InlineLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link className="font-semibold text-[#C56A3C] hover:text-[#a55a30]" href={href}>
      {children}
    </Link>
  );
}
