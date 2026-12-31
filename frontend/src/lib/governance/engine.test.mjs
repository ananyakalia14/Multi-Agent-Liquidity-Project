import assert from "node:assert/strict";
import test from "node:test";
import {
  calculateBusinessCase,
  computeWorkflowTelemetry,
  DEFAULT_BUSINESS_CASE_INPUTS,
} from "./engine.ts";

test("ROI, TCO, and payback use separate operational employee hourly rate (not dev rate)", () => {
  const res = calculateBusinessCase({
    currency: "USD",
    initialImplementationInvestment: 20_000,
    developmentHours: 100,
    costPerDevHour: 100, // dev cost = 10,000 => total initial = 30,000
    monthlyInfraCost: 500,
    monthlySoftwareCost: 300,
    otherMonthlyOpsCost: 200, // monthly recurring = 1,000
    evaluationMonths: 12, // total recurring = 12,000 => TCO = 42,000
    expectedMonthlyOpsSavings: 3_000,
    estimatedHoursSavedPerMonth: 40,
    operationalEmployeeHourlyCost: 50, // hours value = 2,000 (NOT 40 * 100 = 4,000!)
    costPerException: 200, // benchmark only, NOT added to benefits
    efficiencyImprovementPct: 25, // sensitivity only, NOT compounded into base
  });

  assert.equal(res.developmentEffortCost, 10_000);
  assert.equal(res.totalInitialInvestment, 30_000);
  assert.equal(res.monthlyRecurringCost, 1_000);
  assert.equal(res.totalRecurringCost, 12_000);
  assert.equal(res.tco, 42_000);
  assert.equal(res.monthlyHoursSavedValue, 2_000);
  assert.equal(res.monthlyGrossBenefit, 5_000);
  assert.equal(res.grossBenefits, 60_000);
  assert.equal(res.netBenefit, 18_000);
  assert.equal(res.monthlyNetBenefit, 4_000);
  assert.equal(res.roiPct, 42.86);
  assert.equal(res.paybackStatus, "calculated");
  assert.equal(res.paybackMonths, 7.5);
  assert.equal(res.warnings.length, 0);
});

test("zero investment and zero benefits returns null ROI and not_applicable payback", () => {
  const res = calculateBusinessCase(DEFAULT_BUSINESS_CASE_INPUTS);
  assert.equal(res.tco, 0);
  assert.equal(res.grossBenefits, 0);
  assert.equal(res.netBenefit, 0);
  assert.equal(res.roiPct, null);
  assert.equal(res.paybackMonths, null);
  assert.equal(res.paybackStatus, "not_applicable");
});

test("negative / insufficient monthly benefit returns no_payback and negative ROI", () => {
  const res = calculateBusinessCase({
    ...DEFAULT_BUSINESS_CASE_INPUTS,
    initialImplementationInvestment: 10_000,
    monthlyInfraCost: 2_000,
    evaluationMonths: 12,
    expectedMonthlyOpsSavings: 500, // monthly net = -1,500
  });
  assert.equal(res.tco, 34_000);
  assert.equal(res.grossBenefits, 6_000);
  assert.equal(res.netBenefit, -28_000);
  assert.equal(res.roiPct, -82.35);
  assert.equal(res.paybackStatus, "no_payback");
  assert.equal(res.paybackMonths, null);
});

test("zero evaluation months is handled explicitly without defaulting to 12", () => {
  const res = calculateBusinessCase({
    ...DEFAULT_BUSINESS_CASE_INPUTS,
    initialImplementationInvestment: 15_000,
    monthlyInfraCost: 1_000,
    evaluationMonths: 0,
    expectedMonthlyOpsSavings: 5_000,
  });
  assert.equal(res.evaluationMonthsUsed, 0);
  assert.equal(res.totalRecurringCost, 0);
  assert.equal(res.tco, 15_000);
  assert.equal(res.grossBenefits, 0);
  assert.equal(res.netBenefit, -15_000);
  assert.equal(res.roiPct, -100);
  assert.equal(res.cumulativeSeries.length, 1);
  assert.ok(res.warnings.some((w) => w.includes("0 months")));
});

test("hours saved with zero employee hourly rate warns instead of silently using dev rate", () => {
  const res = calculateBusinessCase({
    ...DEFAULT_BUSINESS_CASE_INPUTS,
    developmentHours: 100,
    costPerDevHour: 120,
    estimatedHoursSavedPerMonth: 20,
    operationalEmployeeHourlyCost: 0,
  });
  assert.equal(res.monthlyHoursSavedValue, 0);
  assert.ok(res.warnings.some((w) => w.includes("not monetised")));
});

test("telemetry separates orchestrator and AgentiQX populations and deduplicates duplicates", () => {
  const execs = [
    { execution_id: "EXEC-1", status: "completed" },
    { execution_id: "EXEC-1", status: "completed" }, // duplicate
    { execution_id: "EXEC-2", status: "failed" },
    { execution_id: "EXEC-3", status: "running" }, // non-terminal
  ];
  const orch = [
    { orchestration_run_id: "ORCH-1", current_state: "completed" },
    { orchestration_run_id: "ORCH-1", current_state: "completed" }, // duplicate
    { orchestration_run_id: "ORCH-2", current_state: "running" }, // non-terminal
  ];
  const traces = [
    {
      trace_id: "TRC-1",
      agent_id: "liquidity_intelligence_agent",
      status: "completed",
      iterations: 2,
      tool_calls_count: 1,
      error_code: null,
      started_at: "2026-12-31T00:00:00Z",
      completed_at: "2026-12-31T00:00:04Z",
    },
    {
      trace_id: "TRC-1", // duplicate
      agent_id: "liquidity_intelligence_agent",
      status: "completed",
      iterations: 2,
      tool_calls_count: 1,
      error_code: null,
      started_at: "2026-12-31T00:00:00Z",
      completed_at: "2026-12-31T00:00:04Z",
    },
    {
      trace_id: "TRC-2",
      agent_id: "stress_intelligence_agent",
      status: "completed",
      iterations: 2,
      tool_calls_count: 2,
      error_code: null,
      started_at: "2026-12-31T00:00:00Z",
      completed_at: "2026-12-31T00:00:02Z",
    },
    {
      trace_id: "TRC-3", // invalid negative duration ignored
      agent_id: "funding_strategy_agent",
      status: "completed",
      iterations: 1,
      tool_calls_count: 0,
      error_code: null,
      started_at: "2026-12-31T00:00:10Z",
      completed_at: "2026-12-31T00:00:05Z",
    },
  ];

  const t = computeWorkflowTelemetry(execs, orch, traces);
  assert.equal(t.agentiqxCloud.totalUnique, 3);
  assert.equal(t.agentiqxCloud.duplicatesRemoved, 1);
  assert.equal(t.agentiqxCloud.terminalEvaluated, 2);
  assert.equal(t.agentiqxCloud.successRatePct, 50);

  assert.equal(t.orchestrator.totalUnique, 2);
  assert.equal(t.orchestrator.duplicatesRemoved, 1);
  assert.equal(t.orchestrator.terminalEvaluated, 1);
  assert.equal(t.orchestrator.successRatePct, 100);

  assert.ok(t.traces);
  assert.equal(t.traces.uniqueTraces, 3);
  assert.equal(t.traces.duplicatesRemoved, 1);
  assert.equal(t.traces.durationSampleCount, 2);
  assert.equal(t.traces.avgDurationSec, 3);
  assert.equal(t.traces.toolCallsTotal, 3);
});
