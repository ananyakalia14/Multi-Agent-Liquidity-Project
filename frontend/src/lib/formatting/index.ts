export function formatCurrency(value: string | number | null | undefined, currency = "USD"): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  const locale = currency.toUpperCase() === "INR" ? "en-IN" : "en-US";
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency: currency.toUpperCase(),
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatCompactCurrency(value: string | number, currency = "USD"): string {
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  const locale = currency.toUpperCase() === "INR" ? "en-IN" : "en-US";
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency: currency.toUpperCase(),
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatPercent(value: string | number, decimals = 2): string {
  const num = Number(value);
  if (!Number.isFinite(num)) return "—";
  return `${(num * 100).toFixed(decimals)}%`;
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export function riskBadgeClass(level: string): string {
  switch (level.toLowerCase()) {
    case "critical":
    case "high":
    case "rejected":
    case "failed":
    case "auth_failed":
    case "discrepancy_detected":
    case "severe":
      return "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]";
    case "moderate":
    case "medium":
    case "pending":
    case "pending_approval":
    case "approval_pending":
    case "warning":
    case "reconciled_with_warnings":
      return "bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]";
    case "normal":
    case "low":
    case "approved":
    case "completed":
    case "simulated":
    case "reconciled":
    case "ok":
    case "active":
    case "feasible":
      return "bg-[#ECFDF3] text-[#067647] border-[#ABEFC6]";
    case "recommended":
    case "top_ranked":
      return "bg-[#F5F1FA] text-[#5B2D90] border-[#DFD3EE]";
    case "escalation_required":
    case "infeasible":
      return "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]";
    case "running":
    case "liquidity_analysis_completed":
    case "stress_analysis_completed":
    case "funding_analysis_completed":
    case "simulation_completed":
    case "partially_completed":
    case "configured_no_health_url":
      return "bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]";
    default:
      return "bg-[#F5F1FA] text-[#5B2D90] border-[#DFD3EE]";
  }
}
