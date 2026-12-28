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
      return "bg-[#FEF0F2] text-[#D1354C] border-[#F8CBD2]";
    case "moderate":
    case "pending":
    case "pending_approval":
    case "warning":
    case "reconciled_with_warnings":
      return "bg-[#FEF7E6] text-[#B4690E] border-[#F9DFA9]";
    case "normal":
    case "approved":
    case "completed":
    case "simulated":
    case "reconciled":
    case "ok":
      return "bg-[#ECFAEA] text-[#178F04] border-[#BDEEB5]";
    default:
      return "bg-[#F3ECFA] text-[#6C7293] border-[#E0D4F2]";
  }
}
