"use client";

import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import {
  fetchAccounts,
  fetchApprovals,
  fetchFundingStrategies,
  fetchLiquidityPositions,
  fetchStressAssessments,
  fetchWorkflowExecutions,
} from "@/lib/api";
import { formatCompactCurrency, formatCurrency, formatTimestamp } from "@/lib/formatting";
import type {
  ApprovalRequest,
  BankAccount,
  FundingStrategy,
  LiquidityPosition,
  StressAssessment,
  WorkflowExecution,
} from "@/types";

const RISK_COLORS: Record<string, string> = {
  normal: "#0E8A5E",
  moderate: "#D97706",
  high: "#DC2626",
  critical: "#991B1B",
};

const TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  borderColor: "#E4E7EC",
  boxShadow: "0 4px 12px rgba(16, 24, 40, 0.08)",
};

export default function DashboardPage() {
  const { selectedEntityId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [positions, setPositions] = useState<LiquidityPosition[]>([]);
  const [stress, setStress] = useState<StressAssessment[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [strategies, setStrategies] = useState<FundingStrategy[]>([]);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchAccounts(selectedEntityId),
      fetchLiquidityPositions(selectedEntityId, 90),
      fetchStressAssessments(selectedEntityId),
      fetchApprovals(selectedEntityId),
      fetchFundingStrategies(selectedEntityId),
      fetchWorkflowExecutions(),
    ])
      .then(([acc, pos, str, apr, strat, execs]) => {
        setAccounts(acc);
        setPositions([...pos].reverse());
        setStress(str);
        setApprovals(apr);
        setStrategies(strat);
        setExecutions(execs);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard"))
      .finally(() => setLoading(false));
  }, [selectedEntityId]);

  const currency = accounts[0]?.currency || positions[0]?.currency || "USD";
  const totalLiquidity = accounts.reduce((sum, a) => sum + Number(a.current_balance), 0);
  const latestPos = positions[positions.length - 1];
  const latestStress = stress[0];
  const pendingApprovals = approvals.filter((a) => a.status === "pending").length;

  const riskDist = Object.entries(
    stress.reduce<Record<string, number>>((acc, s) => {
      acc[s.risk_level] = (acc[s.risk_level] || 0) + 1;
      return acc;
    }, {})
  ).map(([name, value]) => ({ name, value }));

  const chartData = positions.slice(-30).map((p) => ({
    date: p.as_of_date.slice(5),
    closing: Number(p.closing_balance),
    inflows: Number(p.total_inflows),
    outflows: Number(p.total_outflows),
  }));

  return (
    <AppShell title="Overview Dashboard" breadcrumb="MoneyFlow / Overview">
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : (
        <div className="space-y-6">
          {/* Primary liquidity KPIs */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <KpiCard
              title="Total Available Liquidity"
              value={formatCurrency(totalLiquidity, currency)}
              subtitle={`${accounts.length} active account(s) across entity`}
            />
            <KpiCard
              title="Latest Daily Inflows"
              value={formatCurrency(latestPos?.total_inflows, currency)}
              subtitle={latestPos ? `As of ${latestPos.as_of_date}` : "No position data"}
              tone="success"
            />
            <KpiCard
              title="Latest Daily Outflows"
              value={formatCurrency(latestPos?.total_outflows, currency)}
              subtitle={latestPos ? `As of ${latestPos.as_of_date}` : "No position data"}
              tone="warning"
            />
            <KpiCard
              title="Projected Closing Balance"
              value={formatCurrency(latestPos?.closing_balance, currency)}
              subtitle="Derived from PostgreSQL liquidity_positions"
            />
            <KpiCard
              title="Current Liquidity Stress"
              value={latestStress ? latestStress.risk_level.toUpperCase() : "—"}
              subtitle={
                latestStress
                  ? `Shortfall: ${formatCurrency(latestStress.shortfall, latestStress.currency)}`
                  : "No assessments recorded"
              }
              tone={
                latestStress?.risk_level === "critical" || latestStress?.risk_level === "high"
                  ? "danger"
                  : latestStress?.risk_level === "moderate"
                  ? "warning"
                  : "success"
              }
            />
            <KpiCard
              title="Pending Treasury Approvals"
              value={String(pendingApprovals)}
              subtitle={`${approvals.length} total approval record(s)`}
              tone={pendingApprovals > 0 ? "warning" : "success"}
            />
          </div>

          {/* Primary trend & risk distribution */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="min-w-0 xl:col-span-2">
              <Panel
                title="Historical Liquidity Position (Last 30 Days)"
                subtitle="Daily closing balance from liquidity_positions"
              >
                {chartData.length === 0 ? (
                  <EmptyState message="No historical liquidity positions found." />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chartData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                        <defs>
                          <linearGradient id="mfBalanceGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#5B2D90" stopOpacity={0.18} />
                            <stop offset="95%" stopColor="#5B2D90" stopOpacity={0.01} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 11, fill: "#667085" }}
                          axisLine={{ stroke: "#E4E7EC" }}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{ fontSize: 11, fill: "#667085" }}
                          axisLine={false}
                          tickLine={false}
                          tickFormatter={(v) => formatCompactCurrency(v, currency)}
                        />
                        <Tooltip
                          formatter={(val: number) => formatCurrency(val, currency)}
                          contentStyle={TOOLTIP_STYLE}
                        />
                        <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
                        <Area
                          type="monotone"
                          dataKey="closing"
                          name="Closing Balance"
                          stroke="#5B2D90"
                          fill="url(#mfBalanceGrad)"
                          strokeWidth={2}
                          activeDot={{ r: 4, fill: "#5B2D90" }}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Panel>
            </div>

            <Panel title="Stress Risk Distribution" subtitle="Assessments by severity tier">
              {riskDist.length === 0 ? (
                <EmptyState message="No stress assessments recorded." />
              ) : (
                <div className="flex flex-col items-center">
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={riskDist}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={56}
                          outerRadius={82}
                          paddingAngle={2}
                          stroke="#FFFFFF"
                          strokeWidth={2}
                        >
                          {riskDist.map((entry) => (
                            <Cell
                              key={entry.name}
                              fill={RISK_COLORS[entry.name] || "#667085"}
                            />
                          ))}
                        </Pie>
                        <Tooltip contentStyle={TOOLTIP_STYLE} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-2 flex flex-wrap justify-center gap-x-4 gap-y-2 text-xs text-[#475467]">
                    {riskDist.map((entry) => (
                      <span key={entry.name} className="inline-flex items-center gap-1.5 capitalize">
                        <span
                          className="h-2.5 w-2.5 rounded-sm"
                          style={{ backgroundColor: RISK_COLORS[entry.name] || "#667085" }}
                        />
                        <span>{entry.name}</span>
                        <span className="font-semibold text-[#101828] tabular-nums">
                          {entry.value}
                        </span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </Panel>
          </div>

          {/* Cash flow comparison */}
          <Panel
            title="Daily Inflows vs Outflows (Last 30 Days)"
            subtitle="Comparative cash-flow movement across active entity"
          >
            {chartData.length === 0 ? (
              <EmptyState message="No cash-flow records available." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={{ stroke: "#E4E7EC" }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={false}
                      tickLine={false}
                      tickFormatter={(v) => formatCompactCurrency(v, currency)}
                    />
                    <Tooltip
                      formatter={(val: number) => formatCurrency(val, currency)}
                      contentStyle={TOOLTIP_STYLE}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
                    <Bar dataKey="inflows" name="Inflows" fill="#0E8A5E" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="outflows" name="Outflows" fill="#2E6DA4" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>

          {/* Bottom operational tables */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Panel
              title="Recent Funding Recommendations"
              subtitle={`${strategies.length} persisted optimisation strategies`}
            >
              {strategies.length === 0 ? (
                <EmptyState message="No funding strategies recorded." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-2 py-2.5">Strategy ID</th>
                        <th className="px-2 py-2.5">Method</th>
                        <th className="px-2 py-2.5 text-right">Required</th>
                        <th className="px-2 py-2.5 text-right">Est. Cost</th>
                        <th className="px-2 py-2.5">Feasible</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {strategies.slice(0, 5).map((s) => (
                        <tr key={s.strategy_id} className="hover:bg-[#F9FAFB]">
                          <td className="px-2 py-2.5 font-mono text-[11px] text-[#344054]">
                            {s.strategy_id}
                          </td>
                          <td className="px-2 py-2.5 text-[#344054]">{s.solver_method}</td>
                          <td className="px-2 py-2.5 text-right font-medium text-[#101828] tabular-nums">
                            {formatCurrency(s.required_funding, s.currency)}
                          </td>
                          <td className="px-2 py-2.5 text-right text-[#344054] tabular-nums">
                            {formatCurrency(s.total_estimated_cost, s.currency)}
                          </td>
                          <td className="px-2 py-2.5">
                            <StatusBadge label={s.feasible ? "feasible" : "infeasible"} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel
              title="Latest Workflow Activity"
              subtitle="Optional AgentiQX execution log"
            >
              {executions.length === 0 ? (
                <EmptyState message="No workflow executions recorded." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[440px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-2 py-2.5">Workflow</th>
                        <th className="px-2 py-2.5">Execution ID</th>
                        <th className="px-2 py-2.5">Status</th>
                        <th className="px-2 py-2.5">Created</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {executions.slice(0, 6).map((e) => (
                        <tr key={e.execution_id} className="hover:bg-[#F9FAFB]">
                          <td className="px-2 py-2.5 font-semibold uppercase text-[#101828]">
                            {e.workflow_key}
                          </td>
                          <td className="px-2 py-2.5 font-mono text-[11px] text-[#344054]">
                            {e.execution_id}
                          </td>
                          <td className="px-2 py-2.5">
                            <StatusBadge label={e.status} />
                          </td>
                          <td className="px-2 py-2.5 text-[#667085]">
                            {formatTimestamp(e.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}
    </AppShell>
  );
}
