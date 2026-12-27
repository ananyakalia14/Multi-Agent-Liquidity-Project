"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { AgentExecutionPanel } from "@/components/shared/AgentExecutionPanel";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import { fetchAccounts, fetchTransactions, runReconciliation } from "@/lib/api";
import { formatCurrency } from "@/lib/formatting";
import type { BankAccount, FinancialTransaction } from "@/types";

export default function LiquidityPage() {
  const { selectedEntityId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [transactions, setTransactions] = useState<FinancialTransaction[]>([]);
  const [search, setSearch] = useState("");
  const [direction, setDirection] = useState<string>("all");
  const [reconReport, setReconReport] = useState<Record<string, unknown> | null>(null);
  const [reconLoading, setReconLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([fetchAccounts(selectedEntityId), fetchTransactions(selectedEntityId, 360)])
      .then(([acc, tx]) => {
        setAccounts(acc);
        setTransactions(tx);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load liquidity data"))
      .finally(() => setLoading(false));
  }, [selectedEntityId]);

  async function handleRunRecon() {
    setReconLoading(true);
    setError(null);
    try {
      const report = await runReconciliation(selectedEntityId, "2026-12-26");
      setReconReport(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setReconLoading(false);
    }
  }

  const filtered = transactions.filter((t) => {
    if (direction !== "all" && t.direction !== direction) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        t.transaction_id.toLowerCase().includes(q) ||
        t.account_id.toLowerCase().includes(q) ||
        (t.counterparty || "").toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <AppShell
      title="Liquidity Intelligence"
      breadcrumb="LiquidityOS / Liquidity Intelligence"
    >
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : (
        <div className="space-y-6">
          <Panel
            title="Account Overview"
            subtitle="Authoritative account balances from PostgreSQL bank_accounts"
            action={
              <button
                onClick={handleRunRecon}
                disabled={reconLoading}
                className="rounded bg-[#14243A] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E3350] disabled:opacity-60"
              >
                {reconLoading ? "Running WF1 Reconciliation…" : "Run WF1 Reconciliation"}
              </button>
            }
          >
            {accounts.length === 0 ? (
              <EmptyState message="No bank accounts found for this entity." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Account ID</th>
                      <th className="pb-2 font-medium">Name</th>
                      <th className="pb-2 font-medium">Type</th>
                      <th className="pb-2 font-medium">Currency</th>
                      <th className="pb-2 text-right font-medium">Opening Balance</th>
                      <th className="pb-2 text-right font-medium">Current Balance</th>
                      <th className="pb-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {accounts.map((a) => (
                      <tr key={a.account_id}>
                        <td className="py-2.5 font-mono">{a.account_id}</td>
                        <td className="py-2.5 font-medium">{a.account_name}</td>
                        <td className="py-2.5 capitalize">{a.account_type}</td>
                        <td className="py-2.5">{a.currency}</td>
                        <td className="py-2.5 text-right tabular-nums">
                          {formatCurrency(a.opening_balance, a.currency)}
                        </td>
                        <td className="py-2.5 text-right font-medium tabular-nums">
                          {formatCurrency(a.current_balance, a.currency)}
                        </td>
                        <td className="py-2.5">
                          <StatusBadge label={a.status === "active" ? "ok" : a.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {reconReport ? (
            <Panel
              title={`Reconciliation Report (${String(reconReport.run_id)})`}
              subtitle={`As of ${String(reconReport.as_of_date || "—")}`}
            >
              <div className="grid grid-cols-2 gap-4 text-xs sm:grid-cols-5">
                <div>
                  <p className="text-[#64748B]">Status</p>
                  <div className="mt-1">
                    <StatusBadge label={String(reconReport.reconciliation_status)} />
                  </div>
                </div>
                <div>
                  <p className="text-[#64748B]">Matched</p>
                  <p className="mt-1 font-semibold tabular-nums">
                    {String(reconReport.matched_transaction_count)}
                  </p>
                </div>
                <div>
                  <p className="text-[#64748B]">Duplicates</p>
                  <p className="mt-1 font-semibold tabular-nums">
                    {String(reconReport.duplicate_transaction_count)}
                  </p>
                </div>
                <div>
                  <p className="text-[#64748B]">Projected Closing</p>
                  <p className="mt-1 font-semibold tabular-nums">
                    {formatCurrency(
                      String(reconReport.projected_closing_balance),
                      String(reconReport.currency)
                    )}
                  </p>
                </div>
                <div>
                  <p className="text-[#64748B]">Variance</p>
                  <p className="mt-1 font-semibold tabular-nums">
                    {formatCurrency(
                      reconReport.reconciliation_variance as string | null,
                      String(reconReport.currency)
                    )}
                  </p>
                </div>
              </div>
            </Panel>
          ) : null}

          <AgentExecutionPanel
            title="Liquidity Intelligence Agent (WF1)"
            endpoint="/agents/liquidity/run"
            defaultPrompt="Retrieve and explain the current liquidity position and latest reconciliation status."
          />

          <Panel
            title="Transaction Explorer"
            subtitle={`Showing ${Math.min(filtered.length, 50)} of ${filtered.length} matching records`}
            action={
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Search ID, account, counterparty…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="rounded border border-[#E3E8EF] px-2.5 py-1 text-xs"
                />
                <select
                  value={direction}
                  onChange={(e) => setDirection(e.target.value)}
                  className="rounded border border-[#E3E8EF] bg-white px-2 py-1 text-xs"
                >
                  <option value="all">All directions</option>
                  <option value="inflow">Inflow</option>
                  <option value="outflow">Outflow</option>
                </select>
              </div>
            }
          >
            {filtered.length === 0 ? (
              <EmptyState message="No transactions match the current filters." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Reference</th>
                      <th className="pb-2 font-medium">Account</th>
                      <th className="pb-2 font-medium">Date</th>
                      <th className="pb-2 font-medium">Direction</th>
                      <th className="pb-2 text-right font-medium">Amount</th>
                      <th className="pb-2 font-medium">Counterparty</th>
                      <th className="pb-2 font-medium">Tag</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {filtered.slice(0, 50).map((t) => (
                      <tr key={t.transaction_id}>
                        <td className="py-2 font-mono text-[11px]">{t.transaction_id}</td>
                        <td className="py-2 font-mono text-[11px]">{t.account_id}</td>
                        <td className="py-2">{t.value_date}</td>
                        <td className="py-2">
                          <StatusBadge label={t.direction === "inflow" ? "ok" : "warning"} />
                        </td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(t.amount, t.currency)}
                        </td>
                        <td className="py-2">{t.counterparty || "—"}</td>
                        <td className="py-2 text-[#64748B]">{t.scenario_tag || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>
      )}
    </AppShell>
  );
}
