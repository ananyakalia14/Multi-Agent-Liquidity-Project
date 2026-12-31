"use client";

import { useState } from "react";

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: "$",
  EUR: "€",
  GBP: "£",
  INR: "₹",
};

export function formatMoneyInputDisplay(value: number, currency = "USD"): string {
  if (!Number.isFinite(value)) return "";
  const sym = CURRENCY_SYMBOLS[currency.toUpperCase()] ?? `${currency.toUpperCase()} `;
  const hasDecimals = Math.abs(value - Math.round(value)) > 0.0001;
  return `${sym}${value.toLocaleString("en-US", {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: 2,
  })}`;
}

export function parseMoneyInput(raw: string): number {
  const cleaned = raw.replace(/[^0-9.-]/g, "");
  if (!cleaned || cleaned === "-" || cleaned === ".") return 0;
  const parsed = Number(cleaned);
  return Number.isFinite(parsed) ? parsed : 0;
}

/**
 * Accessible currency input showing formatted thousands separators ($80,000,000 / $1,347,853.08)
 * when idle, and clean raw numeric editing when focused — preserving exact numeric precision.
 */
export function MoneyInput({
  value,
  onChange,
  currency = "USD",
  className = "mf-input w-full tabular-nums",
  placeholder = "$0",
}: {
  value: number;
  onChange: (next: number) => void;
  currency?: string;
  className?: string;
  placeholder?: string;
}) {
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState("");

  return (
    <input
      type="text"
      inputMode="decimal"
      placeholder={placeholder}
      value={focused ? draft : formatMoneyInputDisplay(value, currency)}
      onFocus={() => {
        setFocused(true);
        setDraft(value === 0 ? "" : String(value));
      }}
      onBlur={() => {
        setFocused(false);
        onChange(Math.max(0, parseMoneyInput(draft)));
      }}
      onChange={(e) => {
        const nextRaw = e.target.value;
        setDraft(nextRaw);
        onChange(Math.max(0, parseMoneyInput(nextRaw)));
      }}
      className={className}
    />
  );
}
