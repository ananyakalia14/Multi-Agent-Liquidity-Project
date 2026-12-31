"use client";

import { AlertTriangle, CheckCircle2, Inbox, Loader2 } from "lucide-react";
import { riskBadgeClass } from "@/lib/formatting";

export function StatusBadge({ label }: { label: string }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize leading-tight ${riskBadgeClass(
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
      ? "bg-[#B42318]"
      : tone === "warning"
      ? "bg-[#B54708]"
      : tone === "success"
      ? "bg-[#067647]"
      : "bg-[#5B2D90]";

  return (
    <div className="group relative overflow-hidden rounded-lg border border-[#E4E7EC] bg-white p-5 shadow-soft transition-all duration-150 hover:border-[#D0D5DD] hover:shadow-card">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
          {title}
        </p>
        <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${accent}`} />
      </div>
      <p className="mt-2.5 text-2xl font-semibold tracking-tight text-[#101828] tabular-nums">
        {value}
      </p>
      {subtitle ? (
        <p className="mt-1.5 text-xs text-[#667085]">{subtitle}</p>
      ) : null}
    </div>
  );
}

export function NoticeBanner({
  tone = "success",
  message,
}: {
  tone?: "success" | "info" | "warning";
  message: string;
}) {
  const styles =
    tone === "warning"
      ? "border-[#FEDF89] bg-[#FFFAEB] text-[#B54708]"
      : tone === "info"
      ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]"
      : "border-[#ABEFC6] bg-[#ECFDF3] text-[#067647]";
  return (
    <div
      className={`flex items-center gap-2.5 rounded-lg border px-4 py-2.5 text-xs font-medium animate-mf-pop ${styles}`}
    >
      <CheckCircle2 className="h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function LoadingState({
  message = "Loading live treasury data…",
}: {
  message?: string;
}) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            className="h-28 animate-pulse rounded-lg border border-[#E4E7EC] bg-white p-5"
          >
            <div className="h-3 w-28 rounded bg-[#EAECF0]" />
            <div className="mt-4 h-7 w-40 rounded bg-[#EAECF0]" />
            <div className="mt-3 h-3 w-24 rounded bg-[#F2F4F7]" />
          </div>
        ))}
      </div>
      <div className="flex items-center justify-center gap-2 rounded-lg border border-[#E4E7EC] bg-white px-6 py-8 text-xs font-medium text-[#667085] shadow-soft">
        <Loader2 className="h-4 w-4 animate-spin text-[#5B2D90]" />
        <span>{message}</span>
      </div>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-4 text-sm text-[#B42318] animate-mf-pop">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <p className="text-xs font-semibold">Unable to complete request</p>
        <p className="mt-0.5 break-words text-xs text-[#912018]">{message}</p>
      </div>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[#D0D5DD] bg-[#F9FAFB] px-6 py-10 text-center text-xs font-medium text-[#667085]">
      <Inbox className="mb-2 h-5 w-5 text-[#98A2B3]" />
      <p>{message}</p>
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
    <section className="min-w-0 overflow-hidden rounded-lg border border-[#E4E7EC] bg-white shadow-soft">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E7EC] bg-[#FCFCFD] px-5 py-3.5">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-[#101828]">{title}</h2>
          {subtitle ? (
            <p className="mt-0.5 text-xs text-[#667085]">{subtitle}</p>
          ) : null}
        </div>
        {action ? <div className="flex flex-wrap items-center gap-2">{action}</div> : null}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}
