import assert from "node:assert/strict";
import test from "node:test";
import { buildAndRankAlternatives, getAllocationAmount } from "./engine.ts";

const baseStress = {
  scenarioKey: "severe_stress",
  scenarioLabel: "Severe Stress",
  projectedClosingBalance: 96_000_000,
  stressOutflow: 46_000_000,
  stressedBalance: 50_000_000,
  shortfall: 30_000_000,
  minimumBuffer: 80_000_000,
  moderateBuffer: 95_000_000,
  criticalBuffer: 60_000_000,
  riskLevel: "critical",
  baseRiskLevel: "critical",
  anomalyEscalated: false,
  bufferCompliant: false,
  triggerWf3: true,
};

const sources = [
  { source_id: "SRC-1", source_name: "Repo", capacity: "18000000", is_available: true, maturity_days: 1 },
  { source_id: "SRC-2", source_name: "CB", capacity: "15000000", is_available: true, maturity_days: 7 },
];
const collateral = [{ eligible_value: "52000000", market_value: "55000000" }];

test("does NOT claim MILP saves money when MILP leaves unmet shortfall vs Greedy", () => {
  const compare = {
    entity_id: "BANK-DEMO-001",
    required_funding: "30000000.00",
    currency: "USD",
    optimised: {
      solver_method: "scipy_milp",
      currency: "USD",
      required_funding: "30000000.00",
      total_allocated: "18000000.00",
      unmet_requirement: "12000000.00",
      total_estimated_cost: "875000.00",
      collateral_constraints_status: "collateral_constrained",
      feasible: false,
      escalation_required: true,
      allocations: [{ source_id: "SRC-1", amount: "18000000.00" }],
      warnings: ["Unmet requirement of 12,000,000.00 USD"],
    },
    greedy_baseline: {
      solver_method: "greedy_baseline",
      currency: "USD",
      required_funding: "30000000.00",
      total_allocated: "30000000.00",
      unmet_requirement: "0.00",
      total_estimated_cost: "2222853.08",
      collateral_constraints_status: "not_evaluated",
      feasible: true,
      escalation_required: false,
      allocations: [
        { source_id: "SRC-1", amount: "18000000.00" },
        { source_id: "SRC-2", amount: "12000000.00" },
      ],
      warnings: [],
    },
    cost_delta_vs_greedy: "-1347853.08",
  };

  const out = buildAndRankAlternatives({
    objective: "minimise_cost",
    stress: baseStress,
    compare,
    sources,
    collateral,
  });

  // Fully feasible alternative outranks infeasible one under minimise_cost
  assert.equal(out.recommended.id, "greedy_baseline");
  // Explanation MUST clarify non-apples-to-apples and MUST NOT claim MILP "saves" money
  const combined = out.explanation.tradeOffs.join(" ");
  assert.ok(combined.includes("NOT apples-to-apples"));
  assert.ok(!combined.toLowerCase().includes("milp saves"));
});

test("when both cover full shortfall, lower-cost MILP wins and explanation reports exact savings", () => {
  const compare = {
    entity_id: "BANK-DEMO-001",
    required_funding: "30000000.00",
    currency: "USD",
    optimised: {
      solver_method: "scipy_milp",
      currency: "USD",
      required_funding: "30000000.00",
      total_allocated: "30000000.00",
      unmet_requirement: "0.00",
      total_estimated_cost: "1500000.00",
      collateral_constraints_status: "satisfied",
      feasible: true,
      escalation_required: false,
      allocations: [{ source_id: "SRC-1", amount: "30000000.00" }],
      warnings: [],
    },
    greedy_baseline: {
      solver_method: "greedy_baseline",
      currency: "USD",
      required_funding: "30000000.00",
      total_allocated: "30000000.00",
      unmet_requirement: "0.00",
      total_estimated_cost: "1800000.00",
      collateral_constraints_status: "not_evaluated",
      feasible: true,
      escalation_required: false,
      allocations: [{ source_id: "SRC-1", amount: "30000000.00" }],
      warnings: [],
    },
    cost_delta_vs_greedy: "-300000.00",
  };

  const out = buildAndRankAlternatives({
    objective: "minimise_cost",
    stress: baseStress,
    compare,
    sources,
    collateral,
  });

  assert.equal(out.recommended.id, "scipy_milp");
  assert.ok(out.explanation.tradeOffs.join(" ").includes("saves 300,000.00"));
});

test("genuine tie between MILP and Greedy is explicitly explained", () => {
  const same = {
    solver_method: "scipy_milp",
    currency: "USD",
    required_funding: "18000000.00",
    total_allocated: "18000000.00",
    unmet_requirement: "0.00",
    total_estimated_cost: "765000.00",
    collateral_constraints_status: "satisfied",
    feasible: true,
    escalation_required: false,
    allocations: [{ source_id: "SRC-1", amount: "18000000.00" }],
    warnings: [],
  };
  const out = buildAndRankAlternatives({
    objective: "minimise_cost",
    stress: { ...baseStress, shortfall: 18_000_000 },
    compare: {
      entity_id: "BANK-DEMO-001",
      required_funding: "18000000.00",
      currency: "USD",
      optimised: same,
      greedy_baseline: { ...same, solver_method: "greedy_baseline" },
      cost_delta_vs_greedy: "0.00",
    },
    sources,
    collateral,
  });

  assert.equal(out.tiedAlternatives.length, 2);
  assert.ok(out.explanation.whyBest.includes("tied on this objective"));
});

test("getAllocationAmount supports both backend 'amount' and 'allocated_amount'", () => {
  assert.equal(getAllocationAmount({ source_id: "SRC-1", amount: "18000000.00" }), 18_000_000);
  assert.equal(getAllocationAmount({ source_id: "SRC-2", allocated_amount: "5000000.50" }), 5_000_000.5);
});
