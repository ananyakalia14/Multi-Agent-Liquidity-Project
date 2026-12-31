"use client";

import { useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Loader2, RefreshCw, Search } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { AgentExecutionPanel } from "@/components/shared/AgentExecutionPanel";
import {
  EmptyState,
  ErrorState,
  KpiCard,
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

  const currency = accounts[0]?.currency || "USD";
  const totalCurrent = accounts.reduce((s, a) => s + Number(a.current_balance), 0);
  const totalInflows = transactions
    .filter((t) => t.direction === "inflow")
    .reduce((s, t) => s + Number(t.amount), 0);
  const totalOutflows = transactions
    .filter((t) => t.direction === "outflow")
    .reduce((s, t) => s + Number(t.amount), 0);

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
      breadcrumb="MoneyFlow / WF1 — Liquidity Intelligence"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <KpiCard
              title="Total Account Liquidity"
              value={formatCurrency(totalCurrent, currency)}
              subtitle={`${accounts.length} active treasury account(s)`}
            />
            <KpiCard
              title="Cumulative Inflows"
              value={formatCurrency(totalInflows, currency)}
              subtitle={`${transactions.filter((t) => t.direction === "inflow").length} inflow records`}
              tone="success"
            />
            <KpiCard
              title="Cumulative Outflows"
              value={formatCurrency(totalOutflows, currency)}
              subtitle={`${transactions.filter((t) => t.direction === "outflow").length} outflow records`}
              tone="warning"
            />
          </div>

          <Panel
            title="Account Overview"
            subtitle="Authoritative account balances from PostgreSQL bank_accounts"
            action={
              <button
                onClick={handleRunRecon}
                disabled={reconLoading}
                className="mf-btn-primary"
              >
                {reconLoading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Reconciling…
                  </>
                ) : (
                  <>
                    <RefreshCw className="h-3.5 w-3.5" />
                    Run WF1 Reconciliation
                  </>
                )}
              </button>
            }
          >
            {accounts.length === 0 ? (
              <EmptyState message="No bank accounts found for this entity." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Account ID</th>
                      <th className="px-3 py-2.5">Account Name</th>
                      <th className="px-3 py-2.5">Type</th>
                      <th className="px-3 py-2.5">Currency</th>
                      <th className="px-3 py-2.5 text-right">Opening Balance</th>
                      <th className="px-3 py-2.5 text-right">Current Balance</th>
                      <th className="px-3 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {accounts.map((a) => (
                      <tr key={a.account_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-3 font-mono text-[11px] text-[#344054]">
                          {a.account_id}
                        </td>
                        <td className="px-3 py-3 font-semibold text-[#101828]">
                          {a.account_name}
                        </td>
                        <td className="px-3 py-3 capitalize text-[#475467]">{a.account_type}</td>
                        <td className="px-3 py-3 font-medium text-[#344054]">{a.currency}</td>
                        <td className="px-3 py-3 text-right text-[#475467] tabular-nums">
                          {formatCurrency(a.opening_balance, a.currency)}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold text-[#101828] tabular-nums">
                          {formatCurrency(a.current_balance, a.currency)}
                        </td>
                        <td className="px-3 py-3">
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
              title={`Reconciliation Report — ${String(reconReport.run_id)}`}
              subtitle={`As of ${String(reconReport.as_of_date || "—")}`}
              action={<StatusBadge label={String(reconReport.reconciliation_status)} />}
            >
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-[#667085]">
                    Matched Transactions
                  </p>
                  <p className="mt-1 text-lg font-semibold text-[#101828] tabular-nums">
                    {String(reconReport.matched_transaction_count)}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-[#667085]">
                    Duplicates Flagged
                  </p>
                  <p className="mt-1 text-lg font-semibold text-[#101828] tabular-nums">
                    {String(reconReport.duplicate_transaction_count)}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-[#667085]">
                    Projected Closing
                  </p>
                  <p className="mt-1 text-lg font-semibold text-[#101828] tabular-nums">
                    {formatCurrency(
                      String(reconReport.projected_closing_balance),
                      String(reconReport.currency)
                    )}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-[#667085]">
                    Variance
                  </p>
                  <p className="mt-1 text-lg font-semibold text-[#101828] tabular-nums">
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
              <>
                <div className="relative">
                  <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#98A2B3]" />
                  <input
                    type="text"
                    placeholder="Search ID, account, counterparty…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="mf-input w-56 pl-8 py-1.5"
                  />
                </div>
                <select
                  value={direction}
                  onChange={(e) => setDirection(e.target.value)}
                  className="mf-select py-1.5"
                >
                  <option value="all">All directions</option>
                  <option value="inflow">Inflows only</option>
                  <option value="outflow">Outflows only</option>
                </select>
              </>
            }
          >
            {filtered.length === 0 ? (
              <EmptyState message="No transactions match the current filters." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Reference</th>
                      <th className="px-3 py-2.5">Account</th>
                      <th className="px-3 py-2.5">Value Date</th>
                      <th className="px-3 py-2.5">Direction</th>
                      <th className="px-3 py-2.5 text-right">Amount</th>
                      <th className="px-3 py-2.5">Counterparty</th>
                      <th className="px-3 py-2.5">Scenario Tag</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {filtered.slice(0, 50).map((t) => (
                      <tr key={t.transaction_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#344054]">
                          {t.transaction_id}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          {t.account_id}
                        </td>
                        <td className="px-3 py-2.5 text-[#475467] tabular-nums">{t.value_date}</td>
                        <td className="px-3 py-2.5">
                          {t.direction === "inflow" ? (
                            <span className="inline-flex items-center gap-1 rounded-md border border-[#ABEFC6] bg-[#ECFDF3] px-2 py-0.5 text-[11px] font-medium text-[#067647]">
                              <ArrowDownLeft className="h-3 w-3" />
                              Inflow
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded-md border border-[#FECDCA] bg-[#FEF3F2] px-2 py-0.5 text-[11px] font-medium text-[#B42318]">
                              <ArrowUpRight className="h-3 w-3" />
                              Outflow
                            </span>
                          )}
                        </td>
                        <td
                          className={`px-3 py-2.5 text-right font-medium tabular-nums ${
                            t.direction === "inflow" ? "text-[#067647]" : "text-[#101828]"
                          }`}
                        >
                          {t.direction === "inflow" ? "+" : "-"}
                          {formatCurrency(t.amount, t.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#344054]">{t.counterparty || "—"}</td>
                        <td className="px-3 py-2.5 text-[#667085]">{t.scenario_tag || "—"}</td>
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
