import type { CollateralRecord, FundingSource } from "@/types";

export type DecisionObjective =
  | "minimise_cost"
  | "maintain_liquidity"
  | "reduce_shortfall"
  | "balance_cost_risk";

export type ScenarioKey = "baseline" | "moderate_stress" | "severe_stress";

export interface DecisionParameters {
  minimumBuffer: number;
  moderateBuffer: number;
  criticalBuffer: number;
  inflowDeltaPct: number;
  outflowDeltaPct: number;
  stressOutflow: number;
  horizonDays: 1 | 3 | 7 | 14;
  evaluateCollateral: boolean;
  maxSettlementLagDays: number | null;
  minMaturityDays: number | null;
}

export interface SolverAllocationPayload {
  solver_method: string;
  currency: string;
  required_funding: string;
  total_allocated: string;
  unmet_requirement: string;
  total_estimated_cost: string;
  collateral_constraints_status: string;
  feasible: boolean;
  escalation_required: boolean;
  approval_required?: boolean;
  simulation_only?: boolean;
  allocations: Array<{
    source_id: string;
    source_name?: string;
    allocated_amount?: string;
    amount?: string;
    unit_cost?: string;
    estimated_cost?: string;
    maturity_days?: number;
    requires_collateral?: boolean;
  }>;
  warnings: string[];
}

export interface FundingCompareResponse {
  entity_id: string;
  required_funding: string;
  currency: string;
  optimised: SolverAllocationPayload;
  greedy_baseline: SolverAllocationPayload;
  cost_delta_vs_greedy: string;
}

export interface StressEvaluationResult {
  scenarioKey: ScenarioKey;
  scenarioLabel: string;
  projectedClosingBalance: number;
  stressOutflow: number;
  stressedBalance: number;
  shortfall: number;
  minimumBuffer: number;
  moderateBuffer: number;
  criticalBuffer: number;
  riskLevel: "normal" | "moderate" | "high" | "critical";
  baseRiskLevel: "normal" | "moderate" | "high" | "critical";
  anomalyEscalated: boolean;
  bufferCompliant: boolean;
  triggerWf3: boolean;
}

export interface DecisionAlternative {
  id: string;
  label: string;
  kind: "baseline_hold" | "milp" | "greedy" | "persisted";
  provenance: "Calculated" | "Source Data";
  projectedPostFundingBalance: number;
  remainingShortfall: number;
  bufferCompliant: boolean;
  totalFundingCost: number;
  allocatedAmount: number;
  unmetRequirement: number;
  availableCapacity: number;
  collateralStatus: string;
  feasible: boolean;
  escalationRequired: boolean;
  riskLevel: string;
  warnings: string[];
  allocations: SolverAllocationPayload["allocations"];
  scoreNote: string;
  recommended: boolean;
  tiedWithTop: boolean;
  weightedMaturityDays: number | null;
}

export const OBJECTIVE_META: Record<
  DecisionObjective,
  { label: string; description: string; criterion: string }
> = {
  minimise_cost: {
    label: "Minimise Funding Cost",
    description: "Select the lowest-cost fully feasible strategy that meets the shortfall.",
    criterion: "Fully feasible (unmet = 0) first, then lowest total_estimated_cost.",
  },
  maintain_liquidity: {
    label: "Maintain Minimum Liquidity",
    description: "Prioritise full minimum buffer compliance above marginal cost savings.",
    criterion: "Buffer compliant (post-funding balance >= minimum_buffer), then lowest cost.",
  },
  reduce_shortfall: {
    label: "Reduce Liquidity Shortfall",
    description: "Maximise gap closure under tight capacity or collateral constraints.",
    criterion: "Lowest remaining unmet_requirement, then lowest cost.",
  },
  balance_cost_risk: {
    label: "Balance Cost & Risk",
    description: "Weigh estimated cost alongside shortfall, collateral status, and escalation risk.",
    criterion: "Composite penalty across unmet gap, escalation flag, collateral risk, and cost.",
  },
};

export const SCENARIO_PRESETS: Record<
  ScenarioKey,
  { label: string; description: string; defaultShock: number; inflowPct: number; outflowPct: number }
> = {
  baseline: {
    label: "Baseline",
    description: "Expected operating cash flows with no incremental stress outflow shock.",
    defaultShock: 0,
    inflowPct: 0,
    outflowPct: 0,
  },
  moderate_stress: {
    label: "Moderate Stress",
    description: "Elevated withdrawal or settlement pressure ($20M stress outflow shock).",
    defaultShock: 20_000_000,
    inflowPct: -5,
    outflowPct: 5,
  },
  severe_stress: {
    label: "Severe Stress",
    description: "Acute deposit run / delayed inflows ($40M stress outflow shock).",
    defaultShock: 40_000_000,
    inflowPct: -15,
    outflowPct: 15,
  },
};

function round2(n: number): number {
  return Math.round((n + Number.EPSILON) * 100) / 100;
}

function fmtMoney(n: number): string {
  return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function getAllocationAmount(
  a: SolverAllocationPayload["allocations"][number]
): number {
  return Number(a.allocated_amount ?? a.amount ?? 0);
}

export function validateParameters(params: DecisionParameters): string[] {
  const errors: string[] = [];
  if (!Number.isFinite(params.minimumBuffer) || params.minimumBuffer < 0) {
    errors.push("Minimum liquidity buffer must be a non-negative number.");
  }
  if (!Number.isFinite(params.moderateBuffer) || params.moderateBuffer < params.minimumBuffer) {
    errors.push("Moderate buffer must be greater than or equal to Minimum buffer.");
  }
  if (
    !Number.isFinite(params.criticalBuffer) ||
    params.criticalBuffer < 0 ||
    params.criticalBuffer > params.minimumBuffer
  ) {
    errors.push("Critical buffer must be between 0 and Minimum buffer.");
  }
  if (!Number.isFinite(params.stressOutflow) || params.stressOutflow < 0) {
    errors.push("Stress outflow shock must be non-negative.");
  }
  if (params.inflowDeltaPct < -90 || params.inflowDeltaPct > 100) {
    errors.push("Expected inflow adjustment must be between -90% and +100%.");
  }
  if (params.outflowDeltaPct < -90 || params.outflowDeltaPct > 200) {
    errors.push("Expected outflow adjustment must be between -90% and +200%.");
  }
  if (
    params.maxSettlementLagDays !== null &&
    (!Number.isInteger(params.maxSettlementLagDays) || params.maxSettlementLagDays < 0)
  ) {
    errors.push("Max settlement lag must be a non-negative integer.");
  }
  if (
    params.minMaturityDays !== null &&
    (!Number.isInteger(params.minMaturityDays) || params.minMaturityDays < 0)
  ) {
    errors.push("Minimum maturity must be a non-negative integer.");
  }
  return errors;
}

export function computeAdjustedClosingBalance(params: {
  baseClosingBalance: number;
  dailyInflows: number;
  dailyOutflows: number;
  inflowDeltaPct: number;
  outflowDeltaPct: number;
}): number {
  const inflowAdj = params.dailyInflows * (params.inflowDeltaPct / 100);
  const outflowAdj = params.dailyOutflows * (params.outflowDeltaPct / 100);
  return round2(params.baseClosingBalance + inflowAdj - outflowAdj);
}

export function evaluateStressParity(input: {
  scenarioKey: ScenarioKey;
  scenarioLabel: string;
  projectedClosingBalance: number;
  stressOutflow: number;
  minimumBuffer: number;
  moderateBuffer: number;
  criticalBuffer: number;
  anomalyCount: number;
  anomalyThreshold?: number;
}): StressEvaluationResult {
  const closing = round2(input.projectedClosingBalance);
  const shock = round2(input.stressOutflow);
  const minimum = round2(input.minimumBuffer);
  const moderate = round2(input.moderateBuffer);
  const critical = round2(input.criticalBuffer);
  const threshold = input.anomalyThreshold ?? 5;

  const stressed = round2(closing - shock);
  const shortfall = round2(Math.max(0, minimum - stressed));

  let baseLevel: "normal" | "moderate" | "high" | "critical";
  if (stressed < critical) {
    baseLevel = "critical";
  } else if (stressed < minimum) {
    baseLevel = "high";
  } else if (stressed < moderate) {
    baseLevel = "moderate";
  } else {
    baseLevel = "normal";
  }

  let finalLevel = baseLevel;
  let anomalyEscalated = false;
  if (input.anomalyCount >= threshold && baseLevel === "normal") {
    finalLevel = "moderate";
    anomalyEscalated = true;
  }

  const triggerWf3 = finalLevel === "high" || finalLevel === "critical";
  return {
    scenarioKey: input.scenarioKey,
    scenarioLabel: input.scenarioLabel,
    projectedClosingBalance: closing,
    stressOutflow: shock,
    stressedBalance: stressed,
    shortfall,
    minimumBuffer: minimum,
    moderateBuffer: moderate,
    criticalBuffer: critical,
    riskLevel: finalLevel,
    baseRiskLevel: baseLevel,
    anomalyEscalated,
    bufferCompliant: stressed >= minimum,
    triggerWf3,
  };
}

function calcWeightedMaturity(
  allocations: SolverAllocationPayload["allocations"],
  sources: FundingSource[]
): number | null {
  if (!allocations || allocations.length === 0) return null;
  const sourceMap = new Map(sources.map((s) => [s.source_id, s]));
  let totalAmt = 0;
  let weighted = 0;
  for (const a of allocations) {
    const amt = getAllocationAmount(a);
    const mat = a.maturity_days ?? sourceMap.get(a.source_id)?.maturity_days;
    if (amt > 0 && typeof mat === "number" && Number.isFinite(mat)) {
      totalAmt += amt;
      weighted += amt * mat;
    }
  }
  return totalAmt > 0 ? round2(weighted / totalAmt) : null;
}

function objectiveScore(objective: DecisionObjective, x: DecisionAlternative): [number, number, number] {
  // Lower tuple is strictly better; first element enforces feasibility/gap rules transparently.
  const infeasibleFlag = x.feasible && x.unmetRequirement <= 0.005 ? 0 : 1;
  if (objective === "minimise_cost") {
    return [infeasibleFlag, x.unmetRequirement, x.totalFundingCost];
  }
  if (objective === "maintain_liquidity") {
    return [x.bufferCompliant ? 0 : 1, x.unmetRequirement, x.totalFundingCost];
  }
  if (objective === "reduce_shortfall") {
    return [x.unmetRequirement, x.bufferCompliant ? 0 : 1, x.totalFundingCost];
  }
  // balance_cost_risk
  const gapPenalty = x.unmetRequirement * 10;
  const escPenalty = x.escalationRequired ? 5_000_000 : 0;
  const collPenalty = /infeas|short|fail|breach/i.test(x.collateralStatus) ? 2_000_000 : 0;
  return [gapPenalty + escPenalty + collPenalty + x.totalFundingCost, x.unmetRequirement, x.totalFundingCost];
}

function compareTuples(a: [number, number, number], b: [number, number, number]): number {
  for (let i = 0; i < 3; i++) {
    const diff = a[i] - b[i];
    if (Math.abs(diff) > 0.005) return diff;
  }
  return 0;
}

export function buildAndRankAlternatives(input: {
  objective: DecisionObjective;
  stress: StressEvaluationResult;
  compare: FundingCompareResponse | null;
  sources: FundingSource[];
  collateral: CollateralRecord[];
}): {
  alternatives: DecisionAlternative[];
  recommended: DecisionAlternative;
  tiedAlternatives: DecisionAlternative[];
  explanation: {
    whyBest: string;
    constraintsActive: string[];
    tradeOffs: string[];
    assumptions: string[];
    unsuitableWhen: string[];
  };
} {
  const { objective, stress, compare, sources, collateral } = input;
  const totalAvailableCapacity = sources
    .filter((s) => s.is_available)
    .reduce((sum, s) => sum + Number(s.capacity || 0), 0);

  const totalEligibleCollateral = collateral.reduce(
    (sum, c) => sum + Number(c.eligible_value || 0),
    0
  );

  const alternatives: DecisionAlternative[] = [
    {
      id: "hold_cash",
      label: "Hold Cash (No New Funding)",
      kind: "baseline_hold",
      provenance: "Calculated",
      projectedPostFundingBalance: stress.stressedBalance,
      remainingShortfall: stress.shortfall,
      bufferCompliant: stress.bufferCompliant,
      totalFundingCost: 0,
      allocatedAmount: 0,
      unmetRequirement: stress.shortfall,
      availableCapacity: totalAvailableCapacity,
      collateralStatus: "none_required",
      feasible: stress.shortfall === 0,
      escalationRequired: stress.shortfall > 0,
      riskLevel: stress.riskLevel,
      warnings:
        stress.shortfall > 0
          ? [`Leaves an unfunded shortfall of ${fmtMoney(stress.shortfall)}.`]
          : [],
      allocations: [],
      scoreNote: stress.shortfall === 0 ? "No funding needed" : "Buffer breached",
      recommended: false,
      tiedWithTop: false,
      weightedMaturityDays: null,
    },
  ];

  let milpAlt: DecisionAlternative | null = null;
  let greedyAlt: DecisionAlternative | null = null;

  if (compare) {
    const milp = compare.optimised;
    const greedy = compare.greedy_baseline;

    const milpAlloc = Number(milp.total_allocated || 0);
    const milpUnmet = Number(milp.unmet_requirement || 0);
    const milpPost = round2(stress.stressedBalance + milpAlloc);

    milpAlt = {
      id: "scipy_milp",
      label: "Constrained MILP (SciPy)",
      kind: "milp",
      provenance: "Calculated",
      projectedPostFundingBalance: milpPost,
      remainingShortfall: milpUnmet,
      bufferCompliant: milpPost >= stress.minimumBuffer - 0.005,
      totalFundingCost: Number(milp.total_estimated_cost || 0),
      allocatedAmount: milpAlloc,
      unmetRequirement: milpUnmet,
      availableCapacity: totalAvailableCapacity,
      collateralStatus: milp.collateral_constraints_status || "not_evaluated",
      feasible: milp.feasible && milpUnmet <= 0.005,
      escalationRequired: milp.escalation_required,
      riskLevel:
        milpUnmet > 0.005 ? "high" : milpPost >= stress.moderateBuffer ? "normal" : "moderate",
      warnings: milp.warnings || [],
      allocations: milp.allocations || [],
      scoreNote: milp.feasible ? "Constraint-optimal" : "Escalation required",
      recommended: false,
      tiedWithTop: false,
      weightedMaturityDays: calcWeightedMaturity(milp.allocations || [], sources),
    };
    alternatives.push(milpAlt);

    const gAlloc = Number(greedy.total_allocated || 0);
    const gUnmet = Number(greedy.unmet_requirement || 0);
    const gPost = round2(stress.stressedBalance + gAlloc);

    greedyAlt = {
      id: "greedy_baseline",
      label: "Greedy Baseline (Decimal)",
      kind: "greedy",
      provenance: "Calculated",
      projectedPostFundingBalance: gPost,
      remainingShortfall: gUnmet,
      bufferCompliant: gPost >= stress.minimumBuffer - 0.005,
      totalFundingCost: Number(greedy.total_estimated_cost || 0),
      allocatedAmount: gAlloc,
      unmetRequirement: gUnmet,
      availableCapacity: totalAvailableCapacity,
      collateralStatus: greedy.collateral_constraints_status || "not_evaluated",
      feasible: greedy.feasible && gUnmet <= 0.005,
      escalationRequired: greedy.escalation_required,
      riskLevel:
        gUnmet > 0.005 ? "high" : gPost >= stress.moderateBuffer ? "normal" : "moderate",
      warnings: greedy.warnings || [],
      allocations: greedy.allocations || [],
      scoreNote: greedy.feasible ? "Unconstrained heuristic" : "Incomplete coverage",
      recommended: false,
      tiedWithTop: false,
      weightedMaturityDays: calcWeightedMaturity(greedy.allocations || [], sources),
    };
    alternatives.push(greedyAlt);
  }

  // Deterministic ranking strictly by selected objective tuple
  const ranked = [...alternatives].sort((a, b) =>
    compareTuples(objectiveScore(objective, a), objectiveScore(objective, b))
  );

  const best = ranked[0];
  best.recommended = true;
  const bestTuple = objectiveScore(objective, best);
  const tiedAlternatives = ranked.filter((alt) => compareTuples(objectiveScore(objective, alt), bestTuple) === 0);
  if (tiedAlternatives.length > 1) {
    for (const alt of tiedAlternatives) alt.tiedWithTop = true;
  }

  const tieNote =
    tiedAlternatives.length > 1
      ? ` Note: ${tiedAlternatives.map((t) => t.label).join(" and ")} are tied on this objective (${OBJECTIVE_META[objective].criterion}).`
      : "";

  const whyBest =
    stress.shortfall === 0
      ? `No incremental funding is required: stressed closing balance (${fmtMoney(stress.stressedBalance)}) stays at or above the minimum buffer (${fmtMoney(stress.minimumBuffer)}). Holding cash avoids unnecessary funding cost.${tieNote}`
      : best.feasible
      ? `"${best.label}" ranks #1 under "${OBJECTIVE_META[objective].label}": it covers the full shortfall (${fmtMoney(best.allocatedAmount)} allocated, ${fmtMoney(0)} unmet) at ${fmtMoney(best.totalFundingCost)} estimated cost and satisfies minimum buffer compliance (collateral status: ${best.collateralStatus}).${tieNote}`
      : `No alternative fully eliminates the shortfall under the active constraints. "${best.label}" ranks #1 because it leaves the smallest unmet requirement (${fmtMoney(best.unmetRequirement)}) and explicitly flags escalation.${tieNote}`;

  const constraintsActive: string[] = [
    `Buffer hierarchy enforced: critical (${fmtMoney(stress.criticalBuffer)}) <= minimum (${fmtMoney(stress.minimumBuffer)}) <= moderate (${fmtMoney(stress.moderateBuffer)}).`,
    `Available funding capacity across ${sources.filter((s) => s.is_available).length} active source(s): ${fmtMoney(totalAvailableCapacity)}.`,
    `Post-haircut eligible collateral pool: ${fmtMoney(totalEligibleCollateral)}.`,
  ];
  if (best.warnings.length > 0) {
    constraintsActive.push(...best.warnings);
  }

  // Apples-to-apples trade-off explanation: NEVER claim MILP "saves" money if it allocated less!
  const tradeOffs: string[] = [];
  if (milpAlt && greedyAlt) {
    const sameAllocation = Math.abs(milpAlt.allocatedAmount - greedyAlt.allocatedAmount) <= 0.01;
    const sameFeasibility = milpAlt.feasible === greedyAlt.feasible;
    const rawCostDelta = round2(milpAlt.totalFundingCost - greedyAlt.totalFundingCost);

    if (!sameAllocation || !sameFeasibility) {
      tradeOffs.push(
        `Direct cost comparison is NOT apples-to-apples: Constrained MILP allocated ${fmtMoney(milpAlt.allocatedAmount)} (unmet: ${fmtMoney(milpAlt.unmetRequirement)}, cost: ${fmtMoney(milpAlt.totalFundingCost)}) while Greedy Baseline allocated ${fmtMoney(greedyAlt.allocatedAmount)} (unmet: ${fmtMoney(greedyAlt.unmetRequirement)}, cost: ${fmtMoney(greedyAlt.totalFundingCost)}). Greedy ignores collateral haircuts, min-draw, settlement lag, and maturity constraints.`
      );
      if (best.id === "greedy_baseline" && !milpAlt.feasible) {
        tradeOffs.push(
          `Greedy ranked ahead solely on funding coverage/feasibility because MILP enforced stricter constraints (${milpAlt.collateralStatus}); verify whether Greedy's allocation is operationally executable before acting.`
        );
      }
    } else if (Math.abs(rawCostDelta) <= 0.01) {
      tradeOffs.push(
        "Constrained MILP and Greedy Baseline allocated the same funding amount at identical estimated cost under the current constraints."
      );
    } else if (rawCostDelta < 0) {
      tradeOffs.push(
        `Both cover the same funding amount (${fmtMoney(milpAlt.allocatedAmount)}); Constrained MILP saves ${fmtMoney(Math.abs(rawCostDelta))} vs. the Greedy Baseline.`
      );
    } else {
      tradeOffs.push(
        `Both cover the same funding amount (${fmtMoney(milpAlt.allocatedAmount)}); Constrained MILP costs ${fmtMoney(rawCostDelta)} more than Greedy Baseline because it enforces collateral/maturity/lag/min-draw constraints.`
      );
    }
  } else {
    tradeOffs.push("Run funding optimisation comparison to evaluate MILP vs. Greedy trade-offs.");
  }

  tradeOffs.push(
    "Holding cash incurs zero funding expense but leaves the bank exposed if stressed outflows breach minimum buffer thresholds."
  );

  const assumptions: string[] = [
    `Scenario stress outflow shock: ${fmtMoney(stress.stressOutflow)}.`,
    "Collateral haircuts are applied using persisted collateral_records eligible_value.",
    "Calculations operate on synthetic demo banking data (is_synthetic=true); recommendations are NOT human-approved banking instructions.",
  ];

  const unsuitableWhen: string[] = [
    "Intraday or multi-day outflow shocks exceed the tested scenario assumption.",
    "A committed funding source becomes unavailable or experiences credit-line withdrawal.",
    "Market-value decline or higher regulatory haircuts reduce eligible collateral below pledged amounts.",
    "Settlement lag prevents funds from arriving in time to meet same-day obligations.",
  ];

  return {
    alternatives: ranked,
    recommended: best,
    tiedAlternatives,
    explanation: {
      whyBest,
      constraintsActive,
      tradeOffs,
      assumptions,
      unsuitableWhen,
    },
  };
}
