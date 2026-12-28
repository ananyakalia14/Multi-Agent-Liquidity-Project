"use client";

import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { riskBadgeClass } from "@/lib/formatting";

export function StatusBadge({ label }: { label: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold capitalize transition-transform duration-200 hover:scale-105 ${riskBadgeClass(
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
      ? "from-[#E84C61] to-[#F59E0B] text-[#E84C61] bg-[#FEF0F2]"
      : tone === "warning"
      ? "from-[#F59E0B] to-[#FBBF24] text-[#B4690E] bg-[#FEF7E6]"
      : tone === "success"
      ? "from-[#21BF06] to-[#3B86D1] text-[#178F04] bg-[#ECFAEA]"
      : "from-[#844FC1] to-[#3B86D1] text-[#844FC1] bg-[#F3ECFA]";
  const [gradFrom, gradTo] = accent.split(" ");
  const dotColor =
    tone === "danger"
      ? "bg-[#E84C61]"
      : tone === "warning"
      ? "bg-[#F59E0B]"
      : tone === "success"
      ? "bg-[#21BF06]"
      : "bg-[#844FC1]";

  return (
    <div className="group relative overflow-hidden rounded-2xl border border-[#E8E6F2] bg-white p-5 shadow-soft transition-all duration-300 hover:-translate-y-1 hover:shadow-lift animate-mf-fade-up">
      <div className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${gradFrom} ${gradTo}`} />
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-bold uppercase tracking-wider text-[#6C7293]">{title}</p>
        <span className={`h-2.5 w-2.5 rounded-full ${dotColor} opacity-80 transition-transform duration-300 group-hover:scale-125`} />
      </div>
      <p className="mt-2.5 text-2xl font-extrabold text-[#2E334D] tabular-nums">{value}</p>
      {subtitle ? <p className="mt-1 text-xs font-medium text-[#6C7293]">{subtitle}</p> : null}
    </div>
  );
}

export function LoadingState({ message = "Loading your MoneyFlow data…" }: { message?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-[#E8E6F2] bg-white p-12 text-sm font-semibold text-[#6C7293] shadow-soft">
      <Loader2 className="h-6 w-6 animate-spin text-[#844FC1]" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-[#F8CBD2] bg-[#FEF0F2] p-4 text-sm text-[#D1354C] animate-mf-pop">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <p className="font-bold">Unable to load backend data</p>
        <p className="mt-0.5 text-xs">{message}</p>
      </div>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#D5C8EA] bg-[#F8F9FA] p-8 text-center text-sm font-medium text-[#6C7293]">
      <Inbox className="mb-2 h-6 w-6 text-[#844FC1]/60" />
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
    <section className="overflow-hidden rounded-2xl border border-[#E8E6F2] bg-white shadow-soft transition-all duration-300 hover:shadow-[0_8px_26px_rgba(132,79,193,0.09)] animate-mf-fade-up">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E8E6F2] bg-[#FCFBFE] px-5 py-4">
        <div>
          <h2 className="text-sm font-extrabold text-[#2E334D]">{title}</h2>
          {subtitle ? <p className="text-xs font-medium text-[#6C7293]">{subtitle}</p> : null}
        </div>
        {action}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}
