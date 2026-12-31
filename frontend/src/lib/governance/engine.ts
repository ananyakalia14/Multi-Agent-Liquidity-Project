import type { AgentTraceSummary, OrchestrationRunDTO } from "@/lib/api";
import type { WorkflowExecution } from "@/types";

export interface BusinessCaseInputs {
  currency: string;
  initialImplementationInvestment: number;
  developmentHours: number;
  costPerDevHour: number;
  monthlyInfraCost: number;
  monthlySoftwareCost: number;
  otherMonthlyOpsCost: number;
  evaluationMonths: number;
  expectedMonthlyOpsSavings: number;
  estimatedHoursSavedPerMonth: number;
  /** Loaded hourly cost of operational/treasury staff (distinct from developer rate). */
  operationalEmployeeHourlyCost: number;
  /** Benchmark reference only — not added to Monthly Gross Benefit to avoid double-counting. */
  costPerException: number;
  /** Drives upside sensitivity chart only — not compounded onto base benefits. */
  efficiencyImprovementPct: number;
}

export interface BusinessCaseResults {
  initialImplementationCost: number;
  developmentEffortCost: number;
  totalInitialInvestment: number;
  monthlyRecurringCost: number;
  totalRecurringCost: number;
  evaluationMonthsUsed: number;
  tco: number;
  monthlyDirectSavings: number;
  monthlyHoursSavedValue: number;
  monthlyGrossBenefit: number;
  grossBenefits: number;
  netBenefit: number;
  monthlyNetBenefit: number;
  roiPct: number | null;
  paybackMonths: number | null;
  paybackStatus: "immediate" | "calculated" | "no_payback" | "not_applicable";
  warnings: string[];
  cumulativeSeries: Array<{
    month: string;
    monthNum: number;
    cumulativeCost: number;
    cumulativeBenefit: number;
    cumulativeNet: number;
  }>;
  sensitivitySeries: Array<{
    scenario: string;
    factor: number;
    grossBenefits: number;
    netBenefit: number;
    roiPct: number | null;
  }>;
}

/**
 * Neutral starting assumptions (all zeros except evaluation horizon & currency)
 * so no example figure is mistaken for actual organisational performance.
 */
export const DEFAULT_BUSINESS_CASE_INPUTS: BusinessCaseInputs = {
  currency: "USD",
  initialImplementationInvestment: 0,
  developmentHours: 0,
  costPerDevHour: 0,
  monthlyInfraCost: 0,
  monthlySoftwareCost: 0,
  otherMonthlyOpsCost: 0,
  evaluationMonths: 12,
  expectedMonthlyOpsSavings: 0,
  estimatedHoursSavedPerMonth: 0,
  operationalEmployeeHourlyCost: 0,
  costPerException: 0,
  efficiencyImprovementPct: 0,
};

/**
 * Clearly-labelled illustrative planning template (user must explicitly click to load).
 */
export const ILLUSTRATIVE_PLANNING_INPUTS: BusinessCaseInputs = {
  currency: "USD",
  initialImplementationInvestment: 25_000,
  developmentHours: 320,
  costPerDevHour: 65,
  monthlyInfraCost: 600,
  monthlySoftwareCost: 400,
  otherMonthlyOpsCost: 500,
  evaluationMonths: 12,
  expectedMonthlyOpsSavings: 3_000,
  estimatedHoursSavedPerMonth: 60,
  operationalEmployeeHourlyCost: 45,
  costPerException: 180,
  efficiencyImprovementPct: 20,
};

function round2(val: number): number {
  return Math.round((val + Number.EPSILON) * 100) / 100;
}

function safeNonNeg(val: number): number {
  return Number.isFinite(val) && val > 0 ? val : 0;
}

/**
 * Transparent, deterministic ROI / TCO calculator:
 * - Initial Investment = Direct Implementation + (Dev Hours * Dev Hourly Rate)
 * - Monthly Recurring Cost = Infra + Software + Other Monthly Ops
 * - TCO = Initial Investment + (Monthly Recurring Cost * Evaluation Months)
 * - Monthly Gross Benefit = Operational Savings + (Operational Hours Saved * Loaded Employee Hourly Cost)
 *   (Uses separate operationalEmployeeHourlyCost — NEVER the developer rate.
 *    costPerException is benchmark-only and efficiencyImprovementPct drives sensitivity only,
 *    preventing double-counting.)
 * - Total Benefits = Monthly Gross Benefit * Evaluation Months
 * - Net Benefit = Total Benefits - TCO
 * - ROI (%) = (Net Benefit / TCO) * 100 (null when TCO == 0)
 * - Payback Period (months) = Initial Investment / (Monthly Gross Benefit - Monthly Recurring Cost)
 */
export function calculateBusinessCase(inputs: BusinessCaseInputs): BusinessCaseResults {
  const warnings: string[] = [];

  const initialImpl = safeNonNeg(inputs.initialImplementationInvestment);
  const devHours = safeNonNeg(inputs.developmentHours);
  const devRate = safeNonNeg(inputs.costPerDevHour);
  const devCost = round2(devHours * devRate);
  const totalInitial = round2(initialImpl + devCost);

  const monthlyRecurring = round2(
    safeNonNeg(inputs.monthlyInfraCost) +
      safeNonNeg(inputs.monthlySoftwareCost) +
      safeNonNeg(inputs.otherMonthlyOpsCost)
  );

  const rawMonths = Number.isFinite(inputs.evaluationMonths)
    ? Math.round(inputs.evaluationMonths)
    : 0;
  const months = Math.max(0, Math.min(120, rawMonths));
  if (months === 0) {
    warnings.push("Evaluation period is 0 months; recurring costs and multi-month benefits are 0.");
  }

  const totalRecurring = round2(monthlyRecurring * months);
  const tco = round2(totalInitial + totalRecurring);

  const monthlyDirectSavings = safeNonNeg(inputs.expectedMonthlyOpsSavings);
  const hoursSaved = safeNonNeg(inputs.estimatedHoursSavedPerMonth);
  const opsHourlyRate = safeNonNeg(inputs.operationalEmployeeHourlyCost);
  if (hoursSaved > 0 && opsHourlyRate === 0) {
    warnings.push(
      "Hours saved per month entered with $0 loaded employee hourly cost; hours saved are not monetised."
    );
  }
  const monthlyHoursSavedValue = round2(hoursSaved * opsHourlyRate);
  const monthlyGrossBenefit = round2(monthlyDirectSavings + monthlyHoursSavedValue);
  const grossBenefits = round2(monthlyGrossBenefit * months);
  const netBenefit = round2(grossBenefits - tco);
  const monthlyNetBenefit = round2(monthlyGrossBenefit - monthlyRecurring);

  const roiPct = tco > 0 ? round2((netBenefit / tco) * 100) : null;

  let paybackMonths: number | null = null;
  let paybackStatus: BusinessCaseResults["paybackStatus"] = "no_payback";
  if (totalInitial === 0 && monthlyGrossBenefit === 0 && monthlyRecurring === 0) {
    paybackStatus = "not_applicable";
  } else if (totalInitial === 0 && monthlyNetBenefit > 0) {
    paybackMonths = 0;
    paybackStatus = "immediate";
  } else if (monthlyNetBenefit > 0) {
    paybackMonths = round2(totalInitial / monthlyNetBenefit);
    paybackStatus = "calculated";
  } else {
    paybackStatus = "no_payback";
  }

  const cumulativeSeries: BusinessCaseResults["cumulativeSeries"] = [];
  if (months === 0) {
    cumulativeSeries.push({
      month: "M0",
      monthNum: 0,
      cumulativeCost: totalInitial,
      cumulativeBenefit: 0,
      cumulativeNet: round2(-totalInitial),
    });
  } else {
    const step = months <= 18 ? 1 : months <= 36 ? 3 : 6;
    for (let m = 0; m <= months; m += step) {
      const cCost = round2(totalInitial + monthlyRecurring * m);
      const cBen = round2(monthlyGrossBenefit * m);
      cumulativeSeries.push({
        month: `M${m}`,
        monthNum: m,
        cumulativeCost: cCost,
        cumulativeBenefit: cBen,
        cumulativeNet: round2(cBen - cCost),
      });
    }
    if (cumulativeSeries[cumulativeSeries.length - 1]?.monthNum !== months) {
      cumulativeSeries.push({
        month: `M${months}`,
        monthNum: months,
        cumulativeCost: tco,
        cumulativeBenefit: grossBenefits,
        cumulativeNet: netBenefit,
      });
    }
  }

  const effUpside = Math.max(0.1, safeNonNeg(inputs.efficiencyImprovementPct) / 100);
  const factors = [
    { scenario: "-30% Benefit", factor: 0.7 },
    { scenario: "-15% Benefit", factor: 0.85 },
    { scenario: "Base Case", factor: 1.0 },
    { scenario: "+15% Benefit", factor: 1.15 },
    { scenario: `+${Math.round(effUpside * 100)}% Eff.`, factor: round2(1 + effUpside) },
  ];
  const sensitivitySeries = factors.map(({ scenario, factor }) => {
    const gb = round2(grossBenefits * factor);
    const nb = round2(gb - tco);
    return {
      scenario,
      factor,
      grossBenefits: gb,
      netBenefit: nb,
      roiPct: tco > 0 ? round2((nb / tco) * 100) : null,
    };
  });

  return {
    initialImplementationCost: initialImpl,
    developmentEffortCost: devCost,
    totalInitialInvestment: totalInitial,
    monthlyRecurringCost: monthlyRecurring,
    totalRecurringCost: totalRecurring,
    evaluationMonthsUsed: months,
    tco,
    monthlyDirectSavings: round2(monthlyDirectSavings),
    monthlyHoursSavedValue,
    monthlyGrossBenefit,
    grossBenefits,
    netBenefit,
    monthlyNetBenefit,
    roiPct,
    paybackMonths,
    paybackStatus,
    warnings,
    cumulativeSeries,
    sensitivitySeries,
  };
}

export interface DatasetTelemetry {
  totalUnique: number;
  duplicatesRemoved: number;
  succeeded: number;
  failed: number;
  inProgressOrOther: number;
  terminalEvaluated: number;
  successRatePct: number | null;
}

export interface WorkflowTelemetrySummary {
  orchestrator: DatasetTelemetry;
  agentiqxCloud: DatasetTelemetry;
  traces: {
    uniqueTraces: number;
    duplicatesRemoved: number;
    completed: number;
    failed: number;
    durationSampleCount: number;
    avgDurationSec: number | null;
    toolCallsTotal: number;
  } | null;
}

function dedupeById<T>(rows: T[], getId: (row: T) => string): { unique: T[]; duplicates: number } {
  const seen = new Set<string>();
  const unique: T[] = [];
  let duplicates = 0;
  for (const row of rows) {
    const id = getId(row);
    if (!id || seen.has(id)) {
      duplicates++;
      continue;
    }
    seen.add(id);
    unique.push(row);
  }
  return { unique, duplicates };
}

/**
 * Separates orchestrator_runs (code-based) and workflow_executions (optional AgentiQX cloud)
 * instead of summing them together, deduplicating each dataset strictly by its unique primary key.
 * Success rate uses terminal evaluated outcomes (succeeded + failed) as explicit denominator.
 */
export function computeWorkflowTelemetry(
  executions: WorkflowExecution[],
  orchRuns: OrchestrationRunDTO[],
  traces: AgentTraceSummary[] | null
): WorkflowTelemetrySummary {
  // 1. Central Orchestrator Runs (deduplicated by orchestration_run_id)
  const dedupedOrch = dedupeById(orchRuns, (r) => r.orchestration_run_id);
  const orchSuccessStates = new Set([
    "completed",
    "approval_pending",
    "simulation_completed",
    "approved",
  ]);
  const orchFailStates = new Set(["failed", "partially_completed"]);
  let oSucc = 0;
  let oFail = 0;
  let oOther = 0;
  for (const r of dedupedOrch.unique) {
    const st = (r.current_state || "").toLowerCase();
    if (orchSuccessStates.has(st)) oSucc++;
    else if (orchFailStates.has(st)) oFail++;
    else oOther++;
  }
  const oDenom = oSucc + oFail;

  // 2. AgentiQX Cloud Executions (deduplicated by execution_id)
  const dedupedExec = dedupeById(executions, (e) => e.execution_id);
  const execFailStates = new Set(["failed", "error", "auth_failed", "timeout"]);
  let eSucc = 0;
  let eFail = 0;
  let eOther = 0;
  for (const e of dedupedExec.unique) {
    const st = (e.status || "").toLowerCase();
    if (st === "completed") eSucc++;
    else if (execFailStates.has(st)) eFail++;
    else eOther++;
  }
  const eDenom = eSucc + eFail;

  // 3. Admin Agent Traces (deduplicated by trace_id)
  let traceSummary: WorkflowTelemetrySummary["traces"] = null;
  if (traces !== null) {
    const dedupedTraces = dedupeById(traces, (t) => t.trace_id);
    let tCompleted = 0;
    let tFailed = 0;
    let toolCallsTotal = 0;
    const durations: number[] = [];
    for (const t of dedupedTraces.unique) {
      if (t.status === "completed") tCompleted++;
      if (t.status === "failed") tFailed++;
      toolCallsTotal += Number.isFinite(t.tool_calls_count) ? t.tool_calls_count : 0;
      if (t.status === "completed" && t.started_at && t.completed_at) {
        const ms = new Date(t.completed_at).getTime() - new Date(t.started_at).getTime();
        if (Number.isFinite(ms) && ms >= 0) {
          durations.push(ms / 1000);
        }
      }
    }
    traceSummary = {
      uniqueTraces: dedupedTraces.unique.length,
      duplicatesRemoved: dedupedTraces.duplicates,
      completed: tCompleted,
      failed: tFailed,
      durationSampleCount: durations.length,
      avgDurationSec:
        durations.length > 0
          ? round2(durations.reduce((s, d) => s + d, 0) / durations.length)
          : null,
      toolCallsTotal,
    };
  }

  return {
    orchestrator: {
      totalUnique: dedupedOrch.unique.length,
      duplicatesRemoved: dedupedOrch.duplicates,
      succeeded: oSucc,
      failed: oFail,
      inProgressOrOther: oOther,
      terminalEvaluated: oDenom,
      successRatePct: oDenom > 0 ? round2((oSucc / oDenom) * 100) : null,
    },
    agentiqxCloud: {
      totalUnique: dedupedExec.unique.length,
      duplicatesRemoved: dedupedExec.duplicates,
      succeeded: eSucc,
      failed: eFail,
      inProgressOrOther: eOther,
      terminalEvaluated: eDenom,
      successRatePct: eDenom > 0 ? round2((eSucc / eDenom) * 100) : null,
    },
    traces: traceSummary,
  };
}

export type RiskSeverity = "Low" | "Medium" | "High";
export type RiskStatus = "Open" | "Mitigated" | "Accepted";

export interface RiskRegisterItem {
  risk_id: string;
  category:
    | "AI reliability"
    | "Data quality"
    | "Model limitations"
    | "External API dependency"
    | "Security & access management"
    | "Operational continuity"
    | "Financial decision risk";
  description: string;
  impact: RiskSeverity;
  likelihood: RiskSeverity;
  mitigation: string;
  status: RiskStatus;
  owner_role: string;
}

export const INITIAL_RISK_REGISTER: RiskRegisterItem[] = [
  {
    risk_id: "RSK-001",
    category: "AI reliability",
    description:
      "Small local or hosted LLMs may misstate numerical values or emit string 'null' for optional parameters.",
    impact: "Medium",
    likelihood: "Medium",
    mitigation:
      "Deterministic Python engines remain authoritative; tool inputs sanitized (_parse_optional_date); LLM outputs clearly separated from source data.",
    status: "Mitigated",
    owner_role: "Engineering Lead",
  },
  {
    risk_id: "RSK-002",
    category: "Data quality",
    description:
      "Platform currently operates on 90 days of synthetic banking data (is_synthetic=true); insufficient for production calibration.",
    impact: "High",
    likelihood: "High",
    mitigation:
      "Synthetic records explicitly tagged; real ERP/core banking feed integration and multi-year history required before live use.",
    status: "Open",
    owner_role: "Treasury Data Owner",
  },
  {
    risk_id: "RSK-003",
    category: "Model limitations",
    description:
      "Statistical anomaly flags (Isolation Forest) indicate outliers only and do not establish confirmed fraud or credit events.",
    impact: "Medium",
    likelihood: "Medium",
    mitigation:
      "System prompts and UI explicitly distinguish statistical anomalies from fraud; human analyst review required.",
    status: "Mitigated",
    owner_role: "Risk Analytics Lead",
  },
  {
    risk_id: "RSK-004",
    category: "External API dependency",
    description:
      "Cloud AgentiQX WF3 endpoint is blocked by an upstream WAF HTTP 403; free-tier Groq quotas impose rate limits.",
    impact: "Medium",
    likelihood: "High",
    mitigation:
      "Code-based FastAPI engines (WF1–WF4) and Decision Studio operate deterministically without requiring AgentiQX or Groq.",
    status: "Mitigated",
    owner_role: "Platform Architect",
  },
  {
    risk_id: "RSK-005",
    category: "Security & access management",
    description:
      "Several local-dev read and legacy engine endpoints lack mandatory JWT require_roles checks.",
    impact: "High",
    likelihood: "Medium",
    mitigation:
      "Apply require_roles across all read/trigger endpoints and replace client-side demo signup before shared/production rollout.",
    status: "Open",
    owner_role: "Security Lead",
  },
  {
    risk_id: "RSK-006",
    category: "Operational continuity",
    description:
      "BaseAgent default timeout (60s) is shorter than Ollama timeout (120s), risking cold-start agent failures.",
    impact: "Low",
    likelihood: "Medium",
    mitigation:
      "Align BaseAgent.timeout_seconds with provider timeout and warm/pin models before executive demonstrations.",
    status: "Open",
    owner_role: "SRE / DevOps",
  },
  {
    risk_id: "RSK-007",
    category: "Financial decision risk",
    description:
      "Automated recommendations could be mistaken for approved banking instructions without governance gates.",
    impact: "High",
    likelihood: "Low",
    mitigation:
      "ENABLE_LIVE_BANKING_EXECUTION is hard-locked false; no LLM approve/reject tool exists; Separation of Duties enforced server-side.",
    status: "Mitigated",
    owner_role: "Treasury Head",
  },
  {
    risk_id: "RSK-008",
    category: "Security & access management",
    description:
      "Dev token endpoint (/api/v1/auth/token) allows role selection for prototype testing and must be disabled in production.",
    impact: "High",
    likelihood: "Low",
    mitigation:
      "Enforce production identity provider (e.g., SSO/Supabase membership claims) when APP_ENV=production.",
    status: "Open",
    owner_role: "Security Lead",
  },
];

export interface GovernanceControl {
  control_id: string;
  control: string;
  status: "Verified" | "Partial" | "Not Implemented";
  evidence: string;
  category: string;
}

export const PLATFORM_CONTROLS: GovernanceControl[] = [
  {
    control_id: "CTL-01",
    control: "Synthetic dataset labelling",
    status: "Verified",
    evidence: "is_synthetic=true persisted across core tables and seed_synthetic_data.py.",
    category: "Data Governance",
  },
  {
    control_id: "CTL-02",
    control: "Human approval for treasury actions",
    status: "Verified",
    evidence: "treasury_tools.py has no approve/reject tool; requires POST /approvals/{id}/decision.",
    category: "Responsible AI",
  },
  {
    control_id: "CTL-03",
    control: "Separation of requester and approver (SoD)",
    status: "Verified",
    evidence: "backend/app/api/v1/governance.py returns HTTP 403 when requested_by == decided_by.",
    category: "Internal Controls",
  },
  {
    control_id: "CTL-04",
    control: "Simulation-only execution & live lock",
    status: "Verified",
    evidence: "backend/app/main.py raises RuntimeError if ENABLE_LIVE_BANKING_EXECUTION=true.",
    category: "Safety Guardrails",
  },
  {
    control_id: "CTL-05",
    control: "Audit trail persistence",
    status: "Verified",
    evidence: "audit_logs table populated on workflow, approval, simulation & orchestration events.",
    category: "Auditability",
  },
  {
    control_id: "CTL-06",
    control: "Deterministic financial & solver engines",
    status: "Verified",
    evidence: "WF1 recon, WF2 ML/stress classifier, WF3 SciPy MILP run purely in Python.",
    category: "Model Governance",
  },
  {
    control_id: "CTL-07",
    control: "Full endpoint JWT authentication",
    status: "Partial",
    evidence: "Agent, orchestrator POST, approvals decision & LLM admin enforce JWT; select dev GET routes remain open.",
    category: "Access Control",
  },
  {
    control_id: "CTL-08",
    control: "External regulatory certification",
    status: "Not Implemented",
    evidence: "Prototype environment — no SOC 2, ISO 27001, or Basel III certification claimed.",
    category: "Compliance",
  },
];

export interface TechEvaluationRow {
  dimension: string;
  rating: "Strong" | "Moderate" | "Needs Attention" | "Pending";
  methodology: string;
  evidence: string;
}

export function buildTechEvaluation(input: {
  openHighRisks: number;
  orchEvaluated: number;
  orchSuccessRate: number | null;
  verifiedControlsCount: number;
  avgTraceDurationSec: number | null;
  traceSampleCount: number;
}): TechEvaluationRow[] {
  return [
    {
      dimension: "Reliability",
      rating:
        input.orchEvaluated === 0 || input.orchSuccessRate === null
          ? "Pending"
          : input.orchSuccessRate >= 95
          ? "Strong"
          : input.orchSuccessRate >= 80
          ? "Moderate"
          : "Needs Attention",
      methodology:
        "Success rate across terminal central orchestrator runs (succeeded / [succeeded + failed]; >=95% Strong).",
      evidence:
        input.orchEvaluated === 0
          ? "No terminal orchestrator runs recorded yet."
          : `${input.orchSuccessRate?.toFixed(1)}% across ${input.orchEvaluated} terminal orchestrator run(s).`,
    },
    {
      dimension: "Maintainability",
      rating: "Strong",
      methodology: "Modular routers, isolated tool registries, reversible Alembic migrations.",
      evidence: "4 reversible migrations (0001–0004), TypeScript strict frontend, 46 pytest unit tests.",
    },
    {
      dimension: "Performance",
      rating:
        input.avgTraceDurationSec === null
          ? "Pending"
          : input.avgTraceDurationSec <= 8
          ? "Strong"
          : "Moderate",
      methodology: "Average completed agent trace latency from agent_traces (<=8s Strong).",
      evidence:
        input.avgTraceDurationSec === null
          ? "No completed admin trace latency samples available in current session."
          : `${input.avgTraceDurationSec.toFixed(2)}s across ${input.traceSampleCount} completed trace(s).`,
    },
    {
      dimension: "Security",
      rating: input.openHighRisks > 1 ? "Needs Attention" : "Moderate",
      methodology: "Presence of RBAC, SoD, simulation locks minus open High-impact security risks.",
      evidence: `${input.verifiedControlsCount} verified controls; ${input.openHighRisks} open High-impact risk(s) (see Risk Register).`,
    },
    {
      dimension: "Cost Efficiency",
      rating: "Strong",
      methodology: "Deterministic engines execute locally without mandatory paid LLM API calls.",
      evidence: "Decision Studio & Governance Centre require 0 Groq/LLM calls.",
    },
    {
      dimension: "Scalability",
      rating: "Pending",
      methodology: "Load/concurrency benchmarks required before rating.",
      evidence: "No formal load testing instrumented in prototype.",
    },
    {
      dimension: "Vendor / External Dependencies",
      rating: "Moderate",
      methodology: "Criticality of third-party APIs relative to core platform availability.",
      evidence:
        "AgentiQX WF3 blocked (WAF 403) and optional Groq free-tier quota limits; local Python path mitigates outage risk.",
    },
  ];
}

export function buildExecutiveSummary(input: {
  currency: string;
  results: BusinessCaseResults;
  openRisks: number;
  verifiedControls: number;
  totalControls: number;
  telemetry: WorkflowTelemetrySummary;
}): string {
  const { results, currency, openRisks, verifiedControls, totalControls, telemetry } = input;
  const fmt = (n: number) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(n);

  const roiPart =
    results.tco === 0
      ? "Enter investment and benefit assumptions in Workspace A to calculate projected ROI and payback period."
      : `Based on user-entered assumptions (${results.evaluationMonthsUsed} mo), projected TCO is ${fmt(results.tco)} against ${fmt(results.grossBenefits)} in gross benefits, yielding a net benefit of ${fmt(results.netBenefit)}${results.roiPct !== null ? ` (${results.roiPct.toFixed(1)}% ROI)` : ""} with ${
          results.paybackStatus === "immediate"
            ? "immediate payback"
            : results.paybackStatus === "not_applicable"
            ? "N/A payback"
            : results.paybackStatus === "calculated" && results.paybackMonths !== null
            ? `an estimated ${results.paybackMonths.toFixed(1)}-month payback`
            : "no payback under current monthly cash flow assumptions"
        }.`;

  const opsPart =
    telemetry.orchestrator.terminalEvaluated > 0 && telemetry.orchestrator.successRatePct !== null
      ? ` Observed orchestrator reliability is ${telemetry.orchestrator.successRatePct.toFixed(1)}% (${telemetry.orchestrator.succeeded}/${telemetry.orchestrator.terminalEvaluated} terminal runs); AgentiQX cloud executions are tracked separately (${telemetry.agentiqxCloud.totalUnique} unique).`
      : ` Observed orchestrator reliability is not yet measured (${telemetry.orchestrator.totalUnique} unique runs); AgentiQX cloud executions are tracked separately (${telemetry.agentiqxCloud.totalUnique} unique).`;

  return `${roiPart}${opsPart} Governance posture shows ${verifiedControls}/${totalControls} verified platform controls and ${openRisks} open technology risk(s). All core business-value and governance figures are computed deterministically with zero LLM inference.`;
}
