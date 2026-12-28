"use client";

import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
  normal: "#21BF06",
  moderate: "#F59E0B",
  high: "#3B86D1",
  critical: "#E84C61",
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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <KpiCard
              title="Total Available Liquidity"
              value={formatCurrency(totalLiquidity, currency)}
              subtitle={`${accounts.length} active account(s)`}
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
                  : "No assessments yet"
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

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="xl:col-span-2">
              <Panel
                title="Historical Liquidity Movement (Last 30 Days)"
                subtitle="Closing balance from PostgreSQL liquidity_positions"
              >
                {chartData.length === 0 ? (
                  <EmptyState message="No historical liquidity positions found." />
                ) : (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chartData}>
                        <CartesianGrid strokeDasharray="4 4" stroke="#E8E6F2" />
                        <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#6C7293" }} />
                        <YAxis
                          tick={{ fontSize: 11, fill: "#6C7293" }}
                          tickFormatter={(v) => formatCompactCurrency(v, currency)}
                        />
                        <Tooltip
                          formatter={(val: number) => formatCurrency(val, currency)}
                          contentStyle={{ fontSize: 12, borderColor: "#E8E6F2", borderRadius: 12, boxShadow: "0 6px 20px rgba(132,79,193,0.12)" }}
                        />
                        <defs>
                          <linearGradient id="mfBalanceGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#844FC1" stopOpacity={0.28} />
                            <stop offset="95%" stopColor="#3B86D1" stopOpacity={0.02} />
                          </linearGradient>
                        </defs>
                        <Area
                          type="monotone"
                          dataKey="closing"
                          name="Closing Balance"
                          stroke="#844FC1"
                          fill="url(#mfBalanceGrad)"
                          strokeWidth={2.5}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Panel>
            </div>

            <Panel title="Liquidity Risk Distribution" subtitle="Count by stress level">
              {riskDist.length === 0 ? (
                <EmptyState message="No stress assessments recorded." />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={riskDist}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={55}
                        outerRadius={85}
                        paddingAngle={3}
                      >
                        {riskDist.map((entry) => (
                          <Cell
                            key={entry.name}
                            fill={RISK_COLORS[entry.name] || "#64748B"}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="flex flex-wrap justify-center gap-3 text-xs">
                    {riskDist.map((entry) => (
                      <span key={entry.name} className="flex items-center gap-1.5 capitalize">
                        <span
                          className="inline-block h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: RISK_COLORS[entry.name] || "#64748B" }}
                        />
                        {entry.name}: {entry.value}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </Panel>
          </div>

          <Panel
            title="Daily Inflows vs Outflows (Last 30 Days)"
            subtitle="Deterministic synthetic cash flows"
          >
            {chartData.length === 0 ? (
              <EmptyState message="No cash-flow records available." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                        <CartesianGrid strokeDasharray="4 4" stroke="#E8E6F2" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#6C7293" }} />
                    <YAxis
                      tick={{ fontSize: 11, fill: "#6C7293" }}
                      tickFormatter={(v) => formatCompactCurrency(v, currency)}
                    />
                    <Tooltip
                      formatter={(val: number) => formatCurrency(val, currency)}
                      contentStyle={{ fontSize: 12, borderColor: "#E8E6F2", borderRadius: 12, boxShadow: "0 6px 20px rgba(132,79,193,0.12)" }}
                    />
                    <Bar dataKey="inflows" name="Inflows" fill="#21BF06" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="outflows" name="Outflows" fill="#3B86D1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Panel title="Recent Funding Recommendations" subtitle={`${strategies.length} persisted strategies`}>
              {strategies.length === 0 ? (
                <EmptyState message="No funding strategies recorded." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E8E6F2] text-[#6C7293]">
                        <th className="pb-2 font-medium">Strategy ID</th>
                        <th className="pb-2 font-medium">Method</th>
                        <th className="pb-2 text-right font-medium">Required</th>
                        <th className="pb-2 text-right font-medium">Est. Cost</th>
                        <th className="pb-2 font-medium">Feasible</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E8E6F2]">
                      {strategies.slice(0, 5).map((s) => (
                        <tr key={s.strategy_id}>
                          <td className="py-2 font-mono text-[11px]">{s.strategy_id}</td>
                          <td className="py-2">{s.solver_method}</td>
                          <td className="py-2 text-right tabular-nums">
                            {formatCurrency(s.required_funding, s.currency)}
                          </td>
                          <td className="py-2 text-right tabular-nums">
                            {formatCurrency(s.total_estimated_cost, s.currency)}
                          </td>
                          <td className="py-2">
                            <StatusBadge label={s.feasible ? "approved" : "high"} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel title="Latest Workflow Activity" subtitle="AgentiQX execution history from PostgreSQL">
              {executions.length === 0 ? (
                <EmptyState message="No workflow executions recorded." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E8E6F2] text-[#6C7293]">
                        <th className="pb-2 font-medium">Workflow</th>
                        <th className="pb-2 font-medium">Execution ID</th>
                        <th className="pb-2 font-medium">Status</th>
                        <th className="pb-2 font-medium">Created</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E8E6F2]">
                      {executions.slice(0, 6).map((e) => (
                        <tr key={e.execution_id}>
                          <td className="py-2 uppercase font-medium">{e.workflow_key}</td>
                          <td className="py-2 font-mono text-[11px]">{e.execution_id}</td>
                          <td className="py-2">
                            <StatusBadge label={e.status} />
                          </td>
                          <td className="py-2 text-[#6C7293]">{formatTimestamp(e.created_at)}</td>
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
