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
import {
  compareFunding,
  fetchCollateral,
  fetchFundingSources,
  optimiseFunding,
} from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/formatting";
import type { CollateralRecord, FundingSource } from "@/types";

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

  return (
    <AppShell
      title="Funding Optimisation"
      breadcrumb="LiquidityOS / Funding Optimisation"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <div className="rounded-md border border-[#EFE0B9] bg-[#FDF8EE] px-4 py-2.5 text-xs text-[#9A6712]">
            <strong>Service availability:</strong> Local FastAPI SciPy MILP optimisation is{" "}
            <strong>available</strong>. Cloud AgentiQX WF3 webhook execution remains blocked by an upstream WAF HTTP 403.
          </div>

          <Panel
            title="Run Funding Optimiser (Greedy Baseline vs Constrained MILP)"
            subtitle="All allocations are validated independently with Decimal arithmetic"
          >
            <div className="flex flex-wrap items-end gap-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Required Funding (USD)
                </label>
                <input
                  type="text"
                  value={requiredFunding}
                  onChange={(e) => setRequiredFunding(e.target.value)}
                  className="w-52 rounded border border-[#E3E8EF] px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <label className="flex items-center gap-2 pb-2 text-xs text-[#1E293B]">
                <input
                  type="checkbox"
                  checked={evaluateCollateral}
                  onChange={(e) => setEvaluateCollateral(e.target.checked)}
                />
                Enforce collateral haircuts
              </label>
              <button
                onClick={handleCompare}
                disabled={busy}
                className="rounded border border-[#14243A] px-3.5 py-1.5 text-xs font-medium text-[#14243A] hover:bg-slate-50 disabled:opacity-60"
              >
                Compare Only
              </button>
              <button
                onClick={handleOptimiseAndSubmit}
                disabled={busy}
                className="rounded bg-[#14243A] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3350] disabled:opacity-60"
              >
                Optimise & Request Approval
              </button>
            </div>

            {milp && greedy ? (
              <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
                {[
                  { label: "Constrained MILP (SciPy)", data: milp },
                  { label: "Greedy Baseline (Decimal)", data: greedy },
                ].map(({ label, data }) => (
                  <div key={label} className="rounded border border-[#E3E8EF] bg-[#F5F7FA] p-4">
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="text-sm font-semibold">{label}</h3>
                      <StatusBadge label={data.feasible ? "approved" : "high"} />
                    </div>
                    <dl className="grid grid-cols-2 gap-2 text-xs">
                      <div>
                        <dt className="text-[#64748B]">Total Cost</dt>
                        <dd className="font-semibold tabular-nums">
                          {formatCurrency(String(data.total_estimated_cost))}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Unmet</dt>
                        <dd className="font-semibold tabular-nums">
                          {formatCurrency(String(data.unmet_requirement))}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Collateral Status</dt>
                        <dd>{String(data.collateral_constraints_status)}</dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Escalation</dt>
                        <dd>{data.escalation_required ? "Required" : "No"}</dd>
                      </div>
                    </dl>
                  </div>
                ))}
              </div>
            ) : null}
          </Panel>

          <AgentExecutionPanel
            title="Funding Strategy Agent (WF3)"
            endpoint="/agents/funding/run"
            defaultPrompt="Retrieve funding sources and collateral positions, and compare MILP vs greedy baseline for a 10000000 USD shortfall."
          />

          <Panel title="Funding Source Inventory" subtitle={`${sources.length} sources from PostgreSQL`}>
            {sources.length === 0 ? (
              <EmptyState message="No funding sources found." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Source ID</th>
                      <th className="pb-2 font-medium">Name</th>
                      <th className="pb-2 text-right font-medium">Capacity</th>
                      <th className="pb-2 text-right font-medium">Unit Cost</th>
                      <th className="pb-2 text-right font-medium">Maturity</th>
                      <th className="pb-2 font-medium">Collateral</th>
                      <th className="pb-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {sources.map((s) => (
                      <tr key={s.source_id}>
                        <td className="py-2 font-mono text-[11px]">{s.source_id}</td>
                        <td className="py-2 font-medium">{s.source_name}</td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(s.capacity, s.currency)}
                        </td>
                        <td className="py-2 text-right tabular-nums">
                          {formatPercent(s.unit_cost, 2)}
                        </td>
                        <td className="py-2 text-right">{s.maturity_days}d</td>
                        <td className="py-2">{s.requires_collateral ? "Required" : "Unsecured"}</td>
                        <td className="py-2">
                          <StatusBadge label={s.is_available ? "ok" : "rejected"} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Collateral Pool" subtitle={`${collateral.length} records`}>
            {collateral.length === 0 ? (
              <EmptyState message="No collateral records found." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Asset</th>
                      <th className="pb-2 font-medium">Linked Source</th>
                      <th className="pb-2 text-right font-medium">Market Value</th>
                      <th className="pb-2 text-right font-medium">Haircut</th>
                      <th className="pb-2 text-right font-medium">Eligible Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {collateral.map((c) => (
                      <tr key={c.collateral_id}>
                        <td className="py-2 font-medium">{c.asset_code}</td>
                        <td className="py-2 font-mono text-[11px]">{c.source_id || "Unpledged"}</td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(c.market_value, c.currency)}
                        </td>
                        <td className="py-2 text-right tabular-nums">{c.haircut_pct}%</td>
                        <td className="py-2 text-right font-medium tabular-nums">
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
