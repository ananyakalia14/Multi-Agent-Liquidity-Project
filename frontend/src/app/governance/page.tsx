"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Briefcase,
  Cpu,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/layout/AppShell";
import { MoneyInput } from "@/components/shared/MoneyInput";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import {
  fetchAgentTraces,
  fetchAgentiQXHealth,
  fetchAuditLogs,
  fetchHealth,
  fetchLlmHealth,
  fetchOrchestrationRuns,
  fetchWorkflowExecutions,
  type AgentTraceSummary,
  type OrchestrationRunDTO,
} from "@/lib/api";
import {
  buildExecutiveSummary,
  buildTechEvaluation,
  calculateBusinessCase,
  computeWorkflowTelemetry,
  DEFAULT_BUSINESS_CASE_INPUTS,
  ILLUSTRATIVE_PLANNING_INPUTS,
  INITIAL_RISK_REGISTER,
  PLATFORM_CONTROLS,
  type BusinessCaseInputs,
  type RiskRegisterItem,
  type RiskStatus,
} from "@/lib/governance/engine";
import { formatCompactCurrency, formatCurrency, formatTimestamp } from "@/lib/formatting";
import type { AuditLog, WorkflowExecution } from "@/types";

const TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  borderColor: "#E4E7EC",
  boxShadow: "0 4px 12px rgba(16, 24, 40, 0.08)",
};

function ProvenancePill({
  kind,
}: {
  kind: "Observed" | "User Input" | "Modelled" | "Not Measured";
}) {
  const cls =
    kind === "Observed"
      ? "border-[#ABEFC6] bg-[#ECFDF3] text-[#067647]"
      : kind === "User Input"
      ? "border-[#FEDF89] bg-[#FFFAEB] text-[#B54708]"
      : kind === "Modelled"
      ? "border-[#DFD3EE] bg-[#F5F1FA] text-[#5B2D90]"
      : "border-[#E4E7EC] bg-[#F2F4F7] text-[#475467]";
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${cls}`}
    >
      {kind}
    </span>
  );
}

export default function GovernancePage() {
  const { session, selectedEntityId } = useAuth();
  const [tab, setTab] = useState<"roi" | "governance">("roi");

  // Live telemetry state (read-only, ZERO LLM inference calls)
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<string>("");
  const [health, setHealth] = useState<{
    status: string;
    database_status: string;
    live_banking_execution_enabled: boolean;
  } | null>(null);
  const [llmHealth, setLlmHealth] = useState<Record<string, unknown> | null>(null);
  const [agentiqxStatus, setAgentiqxStatus] = useState<string>("Not available");
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [orchRuns, setOrchRuns] = useState<OrchestrationRunDTO[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [traces, setTraces] = useState<AgentTraceSummary[] | null>(null);
  const [traceAccessNote, setTraceAccessNote] = useState<string | null>(null);

  // Business case calculator state (session-only; zero DB writes)
  const [inputs, setInputs] = useState<BusinessCaseInputs>(DEFAULT_BUSINESS_CASE_INPUTS);

  // Risk register state (session-only)
  const [risks, setRisks] = useState<RiskRegisterItem[]>(INITIAL_RISK_REGISTER);
  const [riskCategoryFilter, setRiskCategoryFilter] = useState<string>("all");
  const [riskStatusFilter, setRiskStatusFilter] = useState<string>("all");

  useEffect(() => {
    setLoading(true);
    setError(null);
    const isAdmin = session?.role === "admin";

    Promise.all([
      fetchHealth().catch(() => null),
      fetchLlmHealth().catch(() => null),
      fetchAgentiQXHealth().catch(() => null),
      fetchWorkflowExecutions().catch(() => []),
      fetchOrchestrationRuns(selectedEntityId).catch(() => []),
      fetchAuditLogs(200).catch(() => []),
      isAdmin ? fetchAgentTraces(100).catch(() => null) : Promise.resolve(null),
    ])
      .then(([h, llm, aqx, execs, orch, audits, tr]) => {
        setHealth(h);
        setLlmHealth(llm);
        setAgentiqxStatus(aqx?.status || "Not available");
        setExecutions(execs);
        setOrchRuns(orch);
        setAuditLogs(audits);
        setTraces(tr);
        setTraceAccessNote(
          isAdmin
            ? tr
              ? null
              : "Agent trace endpoint unavailable"
            : "Admin role required to inspect agent_traces latency"
        );
        setLoadedAt(new Date().toISOString());
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load governance telemetry.")
      )
      .finally(() => setLoading(false));
  }, [selectedEntityId, session?.role]);

  // Observed operational metrics separated by population & deduplicated by primary key
  const telemetry = useMemo(
    () => computeWorkflowTelemetry(executions, orchRuns, traces),
    [executions, orchRuns, traces]
  );

  const roi = useMemo(() => calculateBusinessCase(inputs), [inputs]);

  const costPerOrchRun =
    telemetry.orchestrator.totalUnique > 0 && roi.tco > 0
      ? Math.round((roi.tco / telemetry.orchestrator.totalUnique) * 100) / 100
      : null;

  const openRisks = risks.filter((r) => r.status === "Open").length;
  const openHighRisks = risks.filter((r) => r.status === "Open" && r.impact === "High").length;
  const verifiedControls = PLATFORM_CONTROLS.filter((c) => c.status === "Verified").length;

  const techEval = useMemo(
    () =>
      buildTechEvaluation({
        openHighRisks,
        orchEvaluated: telemetry.orchestrator.terminalEvaluated,
        orchSuccessRate: telemetry.orchestrator.successRatePct,
        verifiedControlsCount: verifiedControls,
        avgTraceDurationSec: telemetry.traces?.avgDurationSec ?? null,
        traceSampleCount: telemetry.traces?.durationSampleCount ?? 0,
      }),
    [openHighRisks, telemetry, verifiedControls]
  );

  const execSummary = useMemo(
    () =>
      buildExecutiveSummary({
        currency: inputs.currency,
        results: roi,
        openRisks,
        verifiedControls,
        totalControls: PLATFORM_CONTROLS.length,
        telemetry,
      }),
    [inputs.currency, roi, openRisks, verifiedControls, telemetry]
  );

  const filteredRisks = risks.filter((r) => {
    if (riskCategoryFilter !== "all" && r.category !== riskCategoryFilter) return false;
    if (riskStatusFilter !== "all" && r.status !== riskStatusFilter) return false;
    return true;
  });

  function updateRiskStatus(riskId: string, next: RiskStatus) {
    setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? { ...r, status: next } : r)));
  }

  function updateNumberField<K extends keyof BusinessCaseInputs>(key: K, raw: string) {
    const val = raw === "" ? 0 : Number(raw);
    setInputs((prev) => ({ ...prev, [key]: Number.isFinite(val) ? val : 0 }));
  }

  const investmentSplitData = [
    {
      category: "Initial Implementation",
      Amount: roi.totalInitialInvestment,
    },
    {
      category: `Recurring (${inputs.evaluationMonths} mo)`,
      Amount: roi.totalRecurringCost,
    },
  ];

  const benefitVsCostData = [
    {
      metric: `Total (${inputs.evaluationMonths} mo)`,
      "Total Cost (TCO)": roi.tco,
      "Gross Benefits": roi.grossBenefits,
    },
  ];

  const llmConn = (llmHealth?.connection as Record<string, unknown> | undefined) || null;
  const llmProvider = String(llmHealth?.provider || "Not available");
  const llmModel = String(llmHealth?.model_name || "Not available");
  const llmReachable =
    typeof llmConn?.reachable === "boolean"
      ? llmConn.reachable
        ? "Connected"
        : "Unreachable"
      : "Not available";
  const llmToolCalling =
    typeof llmHealth?.tool_calling_enabled === "boolean"
      ? llmHealth.tool_calling_enabled
        ? "Enabled"
        : "Disabled"
      : "Not available";

  return (
    <AppShell
      title="Business Value & Technology Governance"
      breadcrumb="MoneyFlow / Management Intelligence"
    >
      {loading ? (
        <LoadingState message="Reading live workflow telemetry, audit logs, and model metadata…" />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          {/* Executive Summary Strip */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Total TCO
                </p>
                <ProvenancePill kind="Modelled" />
              </div>
              <p className="mt-2 text-lg font-semibold text-[#101828] tabular-nums">
                {formatCompactCurrency(roi.tco, inputs.currency)}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Net Benefit
                </p>
                <ProvenancePill kind="Modelled" />
              </div>
              <p
                className={`mt-2 text-lg font-semibold tabular-nums ${
                  roi.netBenefit < 0 ? "text-[#B42318]" : "text-[#067647]"
                }`}
              >
                {formatCompactCurrency(roi.netBenefit, inputs.currency)}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Est. ROI
                </p>
                <ProvenancePill kind="Modelled" />
              </div>
              <p className="mt-2 text-lg font-semibold text-[#101828] tabular-nums">
                {roi.roiPct !== null ? `${roi.roiPct.toFixed(1)}%` : "—"}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Payback
                </p>
                <ProvenancePill kind="Modelled" />
              </div>
              <p className="mt-2 text-lg font-semibold text-[#101828] tabular-nums">
                {roi.paybackStatus === "immediate"
                  ? "0 mo"
                  : roi.paybackStatus === "calculated" && roi.paybackMonths !== null
                  ? `${roi.paybackMonths.toFixed(1)} mo`
                  : "N/A"}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Orch. Success
                </p>
                <ProvenancePill
                  kind={
                    telemetry.orchestrator.successRatePct !== null
                      ? "Observed"
                      : "Not Measured"
                  }
                />
              </div>
              <p className="mt-2 text-lg font-semibold text-[#101828] tabular-nums">
                {telemetry.orchestrator.successRatePct !== null
                  ? `${telemetry.orchestrator.successRatePct.toFixed(1)}%`
                  : "—"}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Open Risks
                </p>
                <ProvenancePill kind="Observed" />
              </div>
              <p
                className={`mt-2 text-lg font-semibold tabular-nums ${
                  openHighRisks > 0 ? "text-[#B54708]" : "text-[#101828]"
                }`}
              >
                {openRisks}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-3.5 shadow-soft">
              <div className="flex items-center justify-between gap-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                  Controls
                </p>
                <ProvenancePill kind="Observed" />
              </div>
              <p className="mt-2 text-lg font-semibold text-[#067647] tabular-nums">
                {verifiedControls}/{PLATFORM_CONTROLS.length}
              </p>
            </div>
          </div>

          {/* Deterministic Executive Summary */}
          <div className="rounded-lg border border-[#DFD3EE] bg-[#F5F1FA]/55 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5B2D90]">
                Deterministic Executive Summary (Zero LLM Calls)
              </h2>
              <span className="text-[11px] text-[#667085]">
                Telemetry refreshed: {loadedAt ? formatTimestamp(loadedAt) : "—"}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[#344054]">{execSummary}</p>
          </div>

          {/* Two Management Workspaces Tabs */}
          <div className="flex flex-wrap items-center gap-2 border-b border-[#E4E7EC]">
            <button
              type="button"
              onClick={() => setTab("roi")}
              className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${
                tab === "roi"
                  ? "border-[#5B2D90] text-[#5B2D90]"
                  : "border-transparent text-[#667085] hover:text-[#101828]"
              }`}
            >
              <Briefcase className="h-4 w-4" />
              Workspace A — Business Value &amp; ROI
            </button>
            <button
              type="button"
              onClick={() => setTab("governance")}
              className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${
                tab === "governance"
                  ? "border-[#5B2D90] text-[#5B2D90]"
                  : "border-transparent text-[#667085] hover:text-[#101828]"
              }`}
            >
              <ShieldCheck className="h-4 w-4" />
              Workspace B — Technology Governance
            </button>
          </div>

          {/* ===================== WORKSPACE A: BUSINESS VALUE & ROI ===================== */}
          {tab === "roi" ? (
            <div className="space-y-6">
              <Panel
                title="Investment & Benefit Assumptions"
                subtitle="Defaults start at zero so no illustrative numbers are mistaken for actual organisational results."
                action={
                  <>
                    <button
                      type="button"
                      onClick={() => setInputs(ILLUSTRATIVE_PLANNING_INPUTS)}
                      className="mf-btn-brand-outline py-1.5"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Load Illustrative Template
                    </button>
                    <button
                      type="button"
                      onClick={() => setInputs(DEFAULT_BUSINESS_CASE_INPUTS)}
                      className="mf-btn-secondary py-1.5"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Clear to Zero
                    </button>
                  </>
                }
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Currency
                    </label>
                    <select
                      value={inputs.currency}
                      onChange={(e) => setInputs((p) => ({ ...p, currency: e.target.value }))}
                      className="mf-select w-full"
                    >
                      <option value="USD">USD</option>
                      <option value="INR">INR</option>
                      <option value="EUR">EUR</option>
                      <option value="GBP">GBP</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Evaluation Period (months)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={120}
                      value={inputs.evaluationMonths}
                      onChange={(e) => updateNumberField("evaluationMonths", e.target.value)}
                      className="mf-input w-full tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Initial Implementation ({inputs.currency})
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.initialImplementationInvestment}
                      onChange={(v) =>
                        setInputs((p) => ({ ...p, initialImplementationInvestment: v }))
                      }
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Development Effort (hours)
                    </label>
                    <input
                      type="number"
                      min={0}
                      value={inputs.developmentHours}
                      onChange={(e) => updateNumberField("developmentHours", e.target.value)}
                      className="mf-input w-full tabular-nums"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Cost per Dev Hour ({inputs.currency}/hr)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.costPerDevHour}
                      onChange={(v) => setInputs((p) => ({ ...p, costPerDevHour: v }))}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Monthly Infrastructure ({inputs.currency}/mo)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.monthlyInfraCost}
                      onChange={(v) => setInputs((p) => ({ ...p, monthlyInfraCost: v }))}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Monthly Software / APIs ({inputs.currency}/mo)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.monthlySoftwareCost}
                      onChange={(v) => setInputs((p) => ({ ...p, monthlySoftwareCost: v }))}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Other Recurring Ops ({inputs.currency}/mo)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.otherMonthlyOpsCost}
                      onChange={(v) => setInputs((p) => ({ ...p, otherMonthlyOpsCost: v }))}
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Expected Monthly Ops Savings ({inputs.currency}/mo)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.expectedMonthlyOpsSavings}
                      onChange={(v) =>
                        setInputs((p) => ({ ...p, expectedMonthlyOpsSavings: v }))
                      }
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Hours Saved / Month (incremental)
                    </label>
                    <input
                      type="number"
                      min={0}
                      value={inputs.estimatedHoursSavedPerMonth}
                      onChange={(e) =>
                        updateNumberField("estimatedHoursSavedPerMonth", e.target.value)
                      }
                      className="mf-input w-full tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Loaded Employee Rate ({inputs.currency}/hr)
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.operationalEmployeeHourlyCost}
                      onChange={(v) =>
                        setInputs((p) => ({ ...p, operationalEmployeeHourlyCost: v }))
                      }
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Cost / Exception Benchmark ({inputs.currency})
                    </label>
                    <MoneyInput
                      currency={inputs.currency}
                      value={inputs.costPerException}
                      onChange={(v) => setInputs((p) => ({ ...p, costPerException: v }))}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#344054]">
                      Efficiency Upside Sensitivity (%)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={200}
                      value={inputs.efficiencyImprovementPct}
                      onChange={(e) =>
                        updateNumberField("efficiencyImprovementPct", e.target.value)
                      }
                      className="mf-input w-full tabular-nums"
                    />
                  </div>
                </div>
                {roi.warnings.length > 0 ? (
                  <div className="mt-4 rounded-lg border border-[#FEDF89] bg-[#FFFAEB] px-3.5 py-2.5 text-xs text-[#93370D]">
                    <ul className="list-disc space-y-0.5 pl-4">
                      {roi.warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                <p className="mt-3 text-[11px] text-[#667085]">
                  Anti-double-counting rule: enter only incremental operational hours saved not
                  already included in Expected Monthly Ops Savings. Operational hours are valued at{" "}
                  <strong>Loaded Employee Rate</strong> (never the developer rate). Exception
                  benchmark cost and Efficiency % are reference/sensitivity inputs only.
                </p>
              </Panel>

              {/* Contextual empty state when all assumptions remain at zero */}
              {roi.tco === 0 && roi.grossBenefits === 0 ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-[#DFD3EE] bg-[#F5F1FA]/50 px-4 py-3.5 text-xs text-[#344054]">
                  <div>
                    <p className="font-semibold text-[#101828]">
                      No business-case assumptions entered yet
                    </p>
                    <p className="mt-0.5 text-[#667085]">
                      Inputs start at zero so no fabricated figures are presented as actuals. Enter
                      your organisation&apos;s costs and expected benefits above, or load clearly
                      labelled illustrative planning figures.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setInputs(ILLUSTRATIVE_PLANNING_INPUTS)}
                    className="mf-btn-primary shrink-0"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Load Illustrative Template
                  </button>
                </div>
              ) : null}

              {/* Actual vs Estimated Breakdown */}
              <Panel
                title="Actual vs. Estimated Value Breakdown"
                subtitle="Strict separation between observed system telemetry and user-entered financial projections"
              >
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2.5">Metric</th>
                        <th className="px-3 py-2.5">Provenance</th>
                        <th className="px-3 py-2.5 text-right">Value</th>
                        <th className="px-3 py-2.5">Formula / Basis</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Initial Implementation Cost</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="User Input" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {formatCurrency(roi.totalInitialInvestment, inputs.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">Initial + (Dev Hours × Hourly Rate)</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Monthly Recurring Operating Cost</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="User Input" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {formatCurrency(roi.monthlyRecurringCost, inputs.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">Infra + Software/APIs + Other Monthly Ops</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Total Cost of Ownership ({roi.evaluationMonthsUsed} mo)</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Modelled" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {formatCurrency(roi.tco, inputs.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">Initial + (Monthly Recurring × {roi.evaluationMonthsUsed} mo)</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Gross Estimated Benefits ({roi.evaluationMonthsUsed} mo)</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Modelled" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold text-[#067647] tabular-nums">
                          {formatCurrency(roi.grossBenefits, inputs.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">(Ops Savings + Incremental Hours × Loaded Employee Rate) × {roi.evaluationMonthsUsed} mo</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Net Estimated Business Benefit</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Modelled" /></td>
                        <td className={`px-3 py-2.5 text-right font-semibold tabular-nums ${roi.netBenefit < 0 ? "text-[#B42318]" : "text-[#067647]"}`}>
                          {formatCurrency(roi.netBenefit, inputs.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">Gross Benefits − TCO</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">ROI Percentage</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Modelled" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {roi.roiPct !== null ? `${roi.roiPct.toFixed(2)}%` : "Not calculable (TCO = 0)"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">(Net Benefit / TCO) × 100</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Estimated Payback Period</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Modelled" /></td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {roi.paybackStatus === "immediate"
                            ? "Immediate (0 mo)"
                            : roi.paybackStatus === "not_applicable"
                            ? "N/A (no investment / benefit)"
                            : roi.paybackStatus === "calculated" && roi.paybackMonths !== null
                            ? `${roi.paybackMonths.toFixed(1)} months`
                            : "Does not pay back"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">Initial Investment / (Monthly Gross Benefit − Monthly Recurring)</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Cost per Unique Orchestrator Run</td>
                        <td className="px-3 py-2.5">
                          <ProvenancePill kind={costPerOrchRun !== null ? "Modelled" : "Not Measured"} />
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {costPerOrchRun !== null
                            ? formatCurrency(costPerOrchRun, inputs.currency)
                            : "Not yet measured"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">
                          TCO / {telemetry.orchestrator.totalUnique} unique orchestration_runs (AgentiQX cloud excluded)
                        </td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Actual Realised Cost Savings</td>
                        <td className="px-3 py-2.5"><ProvenancePill kind="Not Measured" /></td>
                        <td className="px-3 py-2.5 text-right text-[#667085]">Not yet measured</td>
                        <td className="px-3 py-2.5 text-[#667085]">No pre/post production baseline exists</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </Panel>

              {/* 4 Business Case Charts */}
              {roi.tco === 0 && roi.grossBenefits === 0 ? (
                <Panel
                  title="Business Case Visualisations"
                  subtitle="Charts populate automatically once investment or benefit assumptions are entered"
                >
                  <EmptyState message="Enter cost/benefit assumptions above or click 'Load Illustrative Template' to generate Initial vs. Recurring, Benefits vs. TCO, Break-Even Curve, and ROI Sensitivity charts." />
                </Panel>
              ) : (
              <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
                <Panel title="Initial vs. Recurring Investment" subtitle={`Evaluation horizon: ${inputs.evaluationMonths} months`}>
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={investmentSplitData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                        <XAxis dataKey="category" tick={{ fontSize: 11, fill: "#667085" }} axisLine={{ stroke: "#E4E7EC" }} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#667085" }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCompactCurrency(v, inputs.currency)} />
                        <Tooltip formatter={(v: number) => formatCurrency(v, inputs.currency)} contentStyle={TOOLTIP_STYLE} />
                        <Bar dataKey="Amount" fill="#5B2D90" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>

                <Panel title="Projected Benefits vs. Total Cost" subtitle="Over full evaluation window">
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={benefitVsCostData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                        <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#667085" }} axisLine={{ stroke: "#E4E7EC" }} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#667085" }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCompactCurrency(v, inputs.currency)} />
                        <Tooltip formatter={(v: number) => formatCurrency(v, inputs.currency)} contentStyle={TOOLTIP_STYLE} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="Total Cost (TCO)" fill="#2E6DA4" radius={[3, 3, 0, 0]} />
                        <Bar dataKey="Gross Benefits" fill="#0E8A5E" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>

                <Panel title="Cumulative Net Benefit & Break-Even Curve" subtitle="Zero line indicates break-even point">
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={roi.cumulativeSeries} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                        <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#667085" }} axisLine={{ stroke: "#E4E7EC" }} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#667085" }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCompactCurrency(v, inputs.currency)} />
                        <Tooltip formatter={(v: number) => formatCurrency(v, inputs.currency)} contentStyle={TOOLTIP_STYLE} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <ReferenceLine y={0} stroke="#B42318" strokeDasharray="4 4" label={{ value: "Break-Even", fill: "#B42318", fontSize: 10, position: "insideTopRight" }} />
                        <Line type="monotone" dataKey="cumulativeNet" name="Cumulative Net Benefit" stroke="#5B2D90" strokeWidth={2.5} dot={{ r: 2.5 }} />
                        <Line type="monotone" dataKey="cumulativeBenefit" name="Cumulative Benefits" stroke="#0E8A5E" strokeWidth={1.5} strokeDasharray="4 3" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>

                <Panel title="ROI Sensitivity Analysis" subtitle="Impact of benefit realisation variance on Net Benefit">
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={roi.sensitivitySeries} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                        <XAxis dataKey="scenario" tick={{ fontSize: 10, fill: "#667085" }} axisLine={{ stroke: "#E4E7EC" }} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#667085" }} axisLine={false} tickLine={false} tickFormatter={(v) => formatCompactCurrency(v, inputs.currency)} />
                        <Tooltip formatter={(v: number) => formatCurrency(v, inputs.currency)} contentStyle={TOOLTIP_STYLE} />
                        <ReferenceLine y={0} stroke="#667085" />
                        <Bar dataKey="netBenefit" name="Net Benefit" fill="#2E6DA4" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>
              </div>
              )}
            </div>
          ) : (
            /* ===================== WORKSPACE B: TECHNOLOGY GOVERNANCE ===================== */
            <div className="space-y-6">
              {/* A. AI & Model Governance */}
              <Panel
                title="AI & Model Governance"
                subtitle="Read-only metadata from /api/v1/settings/llm/health (no inference calls triggered)"
                action={<ProvenancePill kind="Observed" />}
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">Provider</p>
                    <p className="mt-1.5 flex items-center gap-1.5 text-sm font-semibold capitalize text-[#101828]">
                      <Cpu className="h-4 w-4 text-[#5B2D90]" />
                      {llmProvider}
                    </p>
                  </div>
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">Configured Model</p>
                    <p className="mt-1.5 truncate font-mono text-xs font-semibold text-[#101828]">
                      {llmModel}
                    </p>
                  </div>
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">Tool Calling</p>
                    <p className="mt-1.5 text-sm font-semibold text-[#101828]">{llmToolCalling}</p>
                  </div>
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">Connection Status</p>
                    <div className="mt-1.5">
                      <StatusBadge label={llmReachable === "Connected" ? "ok" : llmReachable === "Unreachable" ? "failed" : "pending"} />
                    </div>
                  </div>
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">Optional AgentiQX</p>
                    <div className="mt-1.5">
                      <StatusBadge label={agentiqxStatus} />
                    </div>
                  </div>
                </div>
              </Panel>

              {/* B. Operational Performance */}
              <Panel
                title="Operational Performance Telemetry"
                subtitle="Observed strictly from persisted PostgreSQL records — missing metrics marked honestly"
                action={<ProvenancePill kind="Observed" />}
              >
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2.5">Indicator</th>
                        <th className="px-3 py-2.5 text-right">Observed Value</th>
                        <th className="px-3 py-2.5">Source</th>
                        <th className="px-3 py-2.5">Last Updated</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Central Orchestrator Runs (Unique / Terminal)</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {telemetry.orchestrator.totalUnique} ({telemetry.orchestrator.succeeded} passed / {telemetry.orchestrator.failed} failed)
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          orchestration_runs (deduped by orchestration_run_id)
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Orchestrator Success Rate (Terminal Runs)</td>
                        <td className="px-3 py-2.5 text-right font-semibold text-[#067647] tabular-nums">
                          {telemetry.orchestrator.successRatePct !== null
                            ? `${telemetry.orchestrator.successRatePct.toFixed(1)}% (${telemetry.orchestrator.succeeded}/${telemetry.orchestrator.terminalEvaluated})`
                            : "Not available"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          succeeded / (succeeded + failed); in-progress excluded
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">AgentiQX Cloud Executions (Separate Population)</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {telemetry.agentiqxCloud.totalUnique} ({telemetry.agentiqxCloud.succeeded} passed / {telemetry.agentiqxCloud.failed} failed)
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          workflow_executions (deduped by execution_id)
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">AgentiQX Cloud Success Rate (Terminal Runs)</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {telemetry.agentiqxCloud.successRatePct !== null
                            ? `${telemetry.agentiqxCloud.successRatePct.toFixed(1)}% (${telemetry.agentiqxCloud.succeeded}/${telemetry.agentiqxCloud.terminalEvaluated})`
                            : "Not available"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          Kept separate from orchestrator runs (never summed)
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Avg Agent Execution Duration</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {telemetry.traces?.avgDurationSec !== null &&
                          telemetry.traces?.avgDurationSec !== undefined
                            ? `${telemetry.traces.avgDurationSec.toFixed(2)}s (n=${telemetry.traces.durationSampleCount})`
                            : "Not available"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          {traceAccessNote || "agent_traces completed only (deduped by trace_id)"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Recorded Tool Calls (Admin Traces)</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                          {telemetry.traces ? telemetry.traces.toolCallsTotal : "Not available"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          {traceAccessNote || "agent_traces (admin)"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">Audit Events Logged</td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums">{auditLogs.length}</td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">audit_logs (latest 200)</td>
                        <td className="px-3 py-2.5 text-[#667085]">{loadedAt ? formatTimestamp(loadedAt) : "—"}</td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">P95 API Latency / Uptime SLA</td>
                        <td className="px-3 py-2.5 text-right text-[#667085]">Not instrumented</td>
                        <td className="px-3 py-2.5 text-[#667085]">No APM / Prometheus collector configured</td>
                        <td className="px-3 py-2.5 text-[#667085]">—</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </Panel>

              {/* C. Technology Risk Register */}
              <Panel
                title="Technology Risk Register (Session-Only Changes)"
                subtitle="Identified architecture & operational risks — status edits are NOT persisted to PostgreSQL"
                action={
                  <>
                    <ProvenancePill kind="User Input" />
                    <select
                      value={riskCategoryFilter}
                      onChange={(e) => setRiskCategoryFilter(e.target.value)}
                      className="mf-select py-1.5"
                    >
                      <option value="all">All categories</option>
                      {Array.from(new Set(risks.map((r) => r.category))).map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                    <select
                      value={riskStatusFilter}
                      onChange={(e) => setRiskStatusFilter(e.target.value)}
                      className="mf-select py-1.5"
                    >
                      <option value="all">All statuses</option>
                      <option value="Open">Open</option>
                      <option value="Mitigated">Mitigated</option>
                      <option value="Accepted">Accepted</option>
                    </select>
                  </>
                }
              >
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[900px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2.5">ID</th>
                        <th className="px-3 py-2.5">Category</th>
                        <th className="px-3 py-2.5">Description</th>
                        <th className="px-3 py-2.5">Impact</th>
                        <th className="px-3 py-2.5">Likelihood</th>
                        <th className="px-3 py-2.5">Mitigation Strategy</th>
                        <th className="px-3 py-2.5">Owner</th>
                        <th className="px-3 py-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {filteredRisks.map((r) => (
                        <tr key={r.risk_id} className="align-top hover:bg-[#F9FAFB]">
                          <td className="whitespace-nowrap px-3 py-3 font-mono text-[11px] font-semibold text-[#5B2D90]">
                            {r.risk_id}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 font-medium text-[#101828]">
                            {r.category}
                          </td>
                          <td className="max-w-xs px-3 py-3 leading-relaxed text-[#475467]">
                            {r.description}
                          </td>
                          <td className="px-3 py-3"><StatusBadge label={r.impact} /></td>
                          <td className="px-3 py-3"><StatusBadge label={r.likelihood} /></td>
                          <td className="max-w-xs px-3 py-3 leading-relaxed text-[#475467]">
                            {r.mitigation}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-[#344054]">
                            {r.owner_role}
                          </td>
                          <td className="px-3 py-3">
                            <select
                              value={r.status}
                              onChange={(e) =>
                                updateRiskStatus(r.risk_id, e.target.value as RiskStatus)
                              }
                              className="mf-select py-1 text-[11px]"
                            >
                              <option value="Open">Open</option>
                              <option value="Mitigated">Mitigated</option>
                              <option value="Accepted">Accepted</option>
                            </select>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>

              {/* D. Responsible AI & Governance Controls */}
              <Panel
                title="Responsible AI & Verified Platform Controls"
                subtitle="Controls verified directly against source code — no external regulatory certification claimed"
              >
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2.5">ID</th>
                        <th className="px-3 py-2.5">Category</th>
                        <th className="px-3 py-2.5">Control</th>
                        <th className="px-3 py-2.5">Status</th>
                        <th className="px-3 py-2.5">Code / System Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {PLATFORM_CONTROLS.map((c) => (
                        <tr key={c.control_id} className="hover:bg-[#F9FAFB]">
                          <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] font-semibold text-[#5B2D90]">
                            {c.control_id}
                          </td>
                          <td className="whitespace-nowrap px-3 py-2.5 text-[#475467]">
                            {c.category}
                          </td>
                          <td className="px-3 py-2.5 font-medium text-[#101828]">{c.control}</td>
                          <td className="px-3 py-2.5">
                            <StatusBadge
                              label={
                                c.status === "Verified"
                                  ? "ok"
                                  : c.status === "Partial"
                                  ? "warning"
                                  : "pending"
                              }
                            />
                          </td>
                          <td className="px-3 py-2.5 text-[#475467]">{c.evidence}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>

              {/* E. Technology Evaluation Summary */}
              <Panel
                title="Technology Evaluation Summary"
                subtitle="Transparent evidence-based rating methodology — dimensions without data marked Pending"
              >
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2.5">Dimension</th>
                        <th className="px-3 py-2.5">Rating</th>
                        <th className="px-3 py-2.5">Methodology</th>
                        <th className="px-3 py-2.5">Observed Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {techEval.map((row) => (
                        <tr key={row.dimension} className="hover:bg-[#F9FAFB]">
                          <td className="whitespace-nowrap px-3 py-2.5 font-semibold text-[#101828]">
                            {row.dimension}
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge
                              label={
                                row.rating === "Strong"
                                  ? "ok"
                                  : row.rating === "Moderate"
                                  ? "warning"
                                  : row.rating === "Needs Attention"
                                  ? "high"
                                  : "pending"
                              }
                            />
                          </td>
                          <td className="px-3 py-2.5 text-[#475467]">{row.methodology}</td>
                          <td className="px-3 py-2.5 text-[#344054]">{row.evidence}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
