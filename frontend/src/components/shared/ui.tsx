"use client";

import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { riskBadgeClass } from "@/lib/formatting";

export function StatusBadge({ label }: { label: string }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium capitalize ${riskBadgeClass(
        label
      )}`}
    >
      {label.replaceAll("_", " ")}
    </span>
  );
}

export function KpiCard({
  title,
  value,
  subtitle,
  tone = "default",
}: {
  title: string;
  value: string;
  subtitle?: string;
  tone?: "default" | "success" | "warning" | "danger";
}) {
  const accent =
    tone === "danger"
      ? "border-l-[#C54848]"
      : tone === "warning"
      ? "border-l-[#D4932B]"
      : tone === "success"
      ? "border-l-[#16845B]"
      : "border-l-[#14243A]";
  return (
    <div
      className={`rounded-md border border-[#E3E8EF] border-l-4 ${accent} bg-white p-4 shadow-sm`}
    >
      <p className="text-xs font-medium uppercase tracking-wide text-[#64748B]">{title}</p>
      <p className="mt-2 text-xl font-semibold text-[#1E293B] tabular-nums">{value}</p>
      {subtitle ? <p className="mt-1 text-xs text-[#64748B]">{subtitle}</p> : null}
    </div>
  );
}

export function LoadingState({ message = "Loading live data from FastAPI…" }: { message?: string }) {
  return (
    <div className="flex items-center justify-center rounded-md border border-[#E3E8EF] bg-white p-10 text-sm text-[#64748B]">
      <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#14243A]" />
      {message}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-3 rounded-md border border-[#F3CACA] bg-[#FDF2F2] p-4 text-sm text-[#C54848]">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <p className="font-medium">Unable to load backend data</p>
        <p className="mt-0.5 text-xs text-[#9B2C2C]">{message}</p>
      </div>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#E3E8EF] bg-white p-8 text-center text-sm text-[#64748B]">
      <Inbox className="mb-2 h-5 w-5 text-slate-400" />
      {message}
    </div>
  );
}

export function Panel({
  title,
  subtitle,
  action,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-md border border-[#E3E8EF] bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E3E8EF] px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-[#1E293B]">{title}</h2>
          {subtitle ? <p className="text-xs text-[#64748B]">{subtitle}</p> : null}
        </div>
        {action}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}
