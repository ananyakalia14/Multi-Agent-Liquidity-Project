"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Loader2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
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
import {
  compareFunding,
  fetchCollateral,
  fetchFundingSources,
  optimiseFunding,
} from "@/lib/api";
import { formatCompactCurrency, formatCurrency, formatPercent } from "@/lib/formatting";
import type { CollateralRecord, FundingSource } from "@/types";

const TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  borderColor: "#E4E7EC",
  boxShadow: "0 4px 12px rgba(16, 24, 40, 0.08)",
};

export default function FundingPage() {
  const { selectedEntityId, session } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sources, setSources] = useState<FundingSource[]>([]);
  const [collateral, setCollateral] = useState<CollateralRecord[]>([]);
  const [requiredFunding, setRequiredFunding] = useState("22386689.72");
  const [evaluateCollateral, setEvaluateCollateral] = useState(true);
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([fetchFundingSources(selectedEntityId), fetchCollateral(selectedEntityId)])
      .then(([src, col]) => {
        setSources(src);
        setCollateral(col);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load funding data"))
      .finally(() => setLoading(false));
  }, [selectedEntityId]);

  async function handleCompare() {
    setBusy(true);
    setError(null);
    try {
      const res = await compareFunding({
        entity_id: selectedEntityId,
        required_funding: requiredFunding,
        currency: "USD",
        evaluate_collateral: evaluateCollateral,
      });
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleOptimiseAndSubmit() {
    setBusy(true);
    setError(null);
    try {
      const res = await optimiseFunding({
        entity_id: selectedEntityId,
        required_funding: requiredFunding,
        currency: "USD",
        evaluate_collateral: evaluateCollateral,
        create_approval_request: true,
        requested_by: session?.username || "frontend_analyst",
      });
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Optimisation failed");
    } finally {
      setBusy(false);
    }
  }

  const milp = comparison?.optimised as Record<string, unknown> | undefined;
  const greedy = comparison?.greedy_baseline as Record<string, unknown> | undefined;

  const capacityChartData = sources.map((s) => ({
    name: s.source_name,
    capacity: Number(s.capacity),
  }));

  const solverChartData =
    milp && greedy
      ? [
          {
            metric: "Estimated Cost",
            MILP: Number(milp.total_estimated_cost || 0),
            Greedy: Number(greedy.total_estimated_cost || 0),
          },
          {
            metric: "Unmet Requirement",
            MILP: Number(milp.unmet_requirement || 0),
            Greedy: Number(greedy.unmet_requirement || 0),
          },
        ]
      : [];

  return (
    <AppShell
      title="Funding Optimisation"
      breadcrumb="MoneyFlow / WF3 — Funding Optimisation"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <div className="flex items-start gap-2.5 rounded-lg border border-[#FEDF89] bg-[#FFFAEB] px-4 py-2.5 text-xs text-[#B54708]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <strong>Execution Path:</strong> Local FastAPI SciPy MILP optimisation is{" "}
              <strong>available</strong>. Cloud AgentiQX WF3 webhook execution remains blocked by
              an upstream WAF HTTP 403.
            </span>
          </div>

          <Panel
            title="Funding Strategy Optimiser (Recommendation Engine)"
            subtitle="Compare Greedy baseline against constrained SciPy MILP solver with independent Decimal validation"
          >
            <div className="flex flex-wrap items-end gap-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                  Required Funding (USD)
                </label>
                <input
                  type="text"
                  value={requiredFunding}
                  onChange={(e) => setRequiredFunding(e.target.value)}
                  className="mf-input w-56 text-sm font-medium tabular-nums"
                />
              </div>
              <label className="flex items-center gap-2 pb-2.5 text-xs font-medium text-[#344054]">
                <input
                  type="checkbox"
                  checked={evaluateCollateral}
                  onChange={(e) => setEvaluateCollateral(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-[#D0D5DD] accent-[#5B2D90]"
                />
                Enforce collateral haircuts
              </label>
              <button onClick={handleCompare} disabled={busy} className="mf-btn-brand-outline">
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Compare Only
              </button>
              <button onClick={handleOptimiseAndSubmit} disabled={busy} className="mf-btn-primary">
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Optimise &amp; Request Approval
              </button>
            </div>

            {milp && greedy ? (
              <div className="mt-6 space-y-5">
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {[
                    { label: "Recommended: Constrained MILP (SciPy)", data: milp, highlight: true },
                    { label: "Baseline: Greedy Allocation (Decimal)", data: greedy, highlight: false },
                  ].map(({ label, data, highlight }) => (
                    <div
                      key={label}
                      className={`rounded-lg border p-4 ${
                        highlight
                          ? "border-[#DFD3EE] bg-[#F5F1FA]/50"
                          : "border-[#E4E7EC] bg-[#F9FAFB]"
                      }`}
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xs font-semibold text-[#101828]">{label}</h3>
                        <StatusBadge label={data.feasible ? "feasible" : "escalation_required"} />
                      </div>
                      <dl className="grid grid-cols-2 gap-3 text-xs">
                        <div>
                          <dt className="text-[#667085]">Total Estimated Cost</dt>
                          <dd className="mt-0.5 text-sm font-semibold text-[#101828] tabular-nums">
                            {formatCurrency(String(data.total_estimated_cost))}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[#667085]">Unmet Requirement</dt>
                          <dd className="mt-0.5 text-sm font-semibold text-[#101828] tabular-nums">
                            {formatCurrency(String(data.unmet_requirement))}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[#667085]">Collateral Status</dt>
                          <dd className="mt-0.5 font-medium text-[#344054]">
                            {String(data.collateral_constraints_status)}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[#667085]">Escalation Required</dt>
                          <dd className="mt-0.5 font-medium text-[#344054]">
                            {data.escalation_required ? "Yes" : "No"}
                          </dd>
                        </div>
                      </dl>
                    </div>
                  ))}
                </div>

                <div className="h-56 w-full rounded-lg border border-[#E4E7EC] bg-white p-4">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={solverChartData} margin={{ top: 4, right: 12, left: 4, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                      <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#667085" }} axisLine={{ stroke: "#E4E7EC" }} tickLine={false} />
                      <YAxis tick={{ fontSize: 11, fill: "#667085" }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCompactCurrency(v)} />
                      <Tooltip formatter={(v: number) => formatCurrency(v)} contentStyle={TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="MILP" fill="#5B2D90" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="Greedy" fill="#98A2B3" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : null}
          </Panel>

          <AgentExecutionPanel
            title="Funding Strategy Agent (WF3)"
            endpoint="/agents/funding/run"
            defaultPrompt="Retrieve funding sources and collateral positions, and compare MILP vs greedy baseline for a 10000000 USD shortfall."
          />

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="min-w-0 xl:col-span-2">
              <Panel
                title="Available Funding Source Inventory"
                subtitle={`${sources.length} funding source(s) in PostgreSQL`}
              >
                {sources.length === 0 ? (
                  <EmptyState message="No funding sources found." />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[640px] text-left text-xs">
                      <thead>
                        <tr className="mf-table-head">
                          <th className="px-3 py-2.5">Source ID</th>
                          <th className="px-3 py-2.5">Name</th>
                          <th className="px-3 py-2.5 text-right">Capacity</th>
                          <th className="px-3 py-2.5 text-right">Unit Cost</th>
                          <th className="px-3 py-2.5 text-right">Maturity</th>
                          <th className="px-3 py-2.5">Collateral</th>
                          <th className="px-3 py-2.5">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#EAECF0]">
                        {sources.map((s) => (
                          <tr key={s.source_id} className="hover:bg-[#F9FAFB]">
                            <td className="px-3 py-2.5 font-mono text-[11px] text-[#344054]">
                              {s.source_id}
                            </td>
                            <td className="px-3 py-2.5 font-semibold text-[#101828]">
                              {s.source_name}
                            </td>
                            <td className="px-3 py-2.5 text-right font-medium text-[#101828] tabular-nums">
                              {formatCurrency(s.capacity, s.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-right text-[#344054] tabular-nums">
                              {formatPercent(s.unit_cost, 2)}
                            </td>
                            <td className="px-3 py-2.5 text-right text-[#475467] tabular-nums">
                              {s.maturity_days}d
                            </td>
                            <td className="px-3 py-2.5 text-[#475467]">
                              {s.requires_collateral ? "Required" : "Unsecured"}
                            </td>
                            <td className="px-3 py-2.5">
                              <StatusBadge label={s.is_available ? "ok" : "rejected"} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>
            </div>

            <Panel title="Capacity by Source" subtitle="Available liquidity lines">
              {capacityChartData.length === 0 ? (
                <EmptyState message="No funding capacities available." />
              ) : (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={capacityChartData}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" horizontal={false} />
                      <XAxis
                        type="number"
                        tick={{ fontSize: 10, fill: "#667085" }}
                        tickFormatter={(v) => formatCompactCurrency(v)}
                        axisLine={{ stroke: "#E4E7EC" }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={95}
                        tick={{ fontSize: 11, fill: "#344054" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip formatter={(v: number) => formatCurrency(v)} contentStyle={TOOLTIP_STYLE} />
                      <Bar dataKey="capacity" name="Capacity" fill="#5B2D90" radius={[0, 3, 3, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Panel>
          </div>

          <Panel title="Collateral Pool" subtitle={`${collateral.length} record(s) with haircut valuation`}>
            {collateral.length === 0 ? (
              <EmptyState message="No collateral records found." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Asset Code</th>
                      <th className="px-3 py-2.5">Linked Source</th>
                      <th className="px-3 py-2.5 text-right">Market Value</th>
                      <th className="px-3 py-2.5 text-right">Haircut</th>
                      <th className="px-3 py-2.5 text-right">Eligible Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {collateral.map((c) => (
                      <tr key={c.collateral_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-2.5 font-semibold text-[#101828]">{c.asset_code}</td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          {c.source_id || "Unpledged"}
                        </td>
                        <td className="px-3 py-2.5 text-right text-[#475467] tabular-nums">
                          {formatCurrency(c.market_value, c.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-right text-[#475467] tabular-nums">
                          {c.haircut_pct}%
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold text-[#101828] tabular-nums">
                          {formatCurrency(c.eligible_value, c.currency)}
                        </td>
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
