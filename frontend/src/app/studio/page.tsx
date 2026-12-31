"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Info,
  Loader2,
  Play,
  RotateCcw,
  Save,
  Scale,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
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
  NoticeBanner,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import {
  compareFunding,
  fetchAccounts,
  fetchAnomalies,
  fetchCollateral,
  fetchFundingSources,
  fetchFundingStrategies,
  fetchLiquidityPositions,
  runForecast,
  runStressAssessment,
} from "@/lib/api";
import {
  buildAndRankAlternatives,
  computeAdjustedClosingBalance,
  evaluateStressParity,
  getAllocationAmount,
  OBJECTIVE_META,
  SCENARIO_PRESETS,
  validateParameters,
  type DecisionObjective,
  type DecisionParameters,
  type FundingCompareResponse,
  type ScenarioKey,
} from "@/lib/decision/engine";
import { formatCompactCurrency, formatCurrency } from "@/lib/formatting";
import type {
  AnomalyRecord,
  BankAccount,
  CollateralRecord,
  FundingSource,
  FundingStrategy,
  LiquidityPosition,
} from "@/types";

const TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  borderColor: "#E4E7EC",
  boxShadow: "0 4px 12px rgba(16, 24, 40, 0.08)",
};

function ProvenanceTag({
  type,
}: {
  type: "Source Data" | "Forecast" | "Assumption" | "Calculated";
}) {
  const styles =
    type === "Source Data"
      ? "border-[#ABEFC6] bg-[#ECFDF3] text-[#067647]"
      : type === "Forecast"
      ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]"
      : type === "Assumption"
      ? "border-[#FEDF89] bg-[#FFFAEB] text-[#B54708]"
      : "border-[#DFD3EE] bg-[#F5F1FA] text-[#5B2D90]";
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${styles}`}
    >
      {type}
    </span>
  );
}

const DEFAULT_PARAMS: DecisionParameters = {
  minimumBuffer: 80_000_000,
  moderateBuffer: 95_000_000,
  criticalBuffer: 60_000_000,
  inflowDeltaPct: 0,
  outflowDeltaPct: 0,
  stressOutflow: 20_000_000,
  horizonDays: 7,
  evaluateCollateral: true,
  maxSettlementLagDays: null,
  minMaturityDays: null,
};

export default function DecisionStudioPage() {
  const { selectedEntityId } = useAuth();

  // Source data from existing read-only APIs
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [positions, setPositions] = useState<LiquidityPosition[]>([]);
  const [sources, setSources] = useState<FundingSource[]>([]);
  const [collateral, setCollateral] = useState<CollateralRecord[]>([]);
  const [anomalies, setAnomalies] = useState<AnomalyRecord[]>([]);
  const [strategies, setStrategies] = useState<FundingStrategy[]>([]);

  // Studio decision state (temporary client session; no DB table needed)
  const [objective, setObjective] = useState<DecisionObjective>("balance_cost_risk");
  const [scenario, setScenario] = useState<ScenarioKey>("moderate_stress");
  const [params, setParams] = useState<DecisionParameters>(DEFAULT_PARAMS);

  // Live deterministic engine outputs
  const [compareResp, setCompareResp] = useState<FundingCompareResponse | null>(null);
  const [forecastClosing, setForecastClosing] = useState<number | null>(null);
  const [forecastMeta, setForecastMeta] = useState<string | null>(null);
  const [evalBusy, setEvalBusy] = useState(false);
  const [forecastBusy, setForecastBusy] = useState(false);
  const [persistBusy, setPersistBusy] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    setNotice(null);
    setCompareResp(null);
    setForecastClosing(null);
    setForecastMeta(null);

    Promise.all([
      fetchAccounts(selectedEntityId),
      fetchLiquidityPositions(selectedEntityId, 30),
      fetchFundingSources(selectedEntityId),
      fetchCollateral(selectedEntityId),
      fetchAnomalies(selectedEntityId),
      fetchFundingStrategies(selectedEntityId),
    ])
      .then(([acc, pos, src, col, anm, strat]) => {
        setAccounts(acc);
        setPositions(pos);
        setSources(src);
        setCollateral(col);
        setAnomalies(anm);
        setStrategies(strat);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load entity data for Decision Studio.")
      )
      .finally(() => setLoading(false));
  }, [selectedEntityId]);

  const currency = accounts[0]?.currency || positions[0]?.currency || "USD";
  const latestPos = positions[0]; // API returns desc order; double-check safely below
  const newestPos = useMemo(() => {
    if (positions.length === 0) return null;
    return [...positions].sort((a, b) => b.as_of_date.localeCompare(a.as_of_date))[0];
  }, [positions]);

  const totalAvailableLiquidity = useMemo(
    () => accounts.reduce((s, a) => s + Number(a.current_balance || 0), 0),
    [accounts]
  );
  const totalEligibleCollateral = useMemo(
    () => collateral.reduce((s, c) => s + Number(c.eligible_value || 0), 0),
    [collateral]
  );
  const totalMarketCollateral = useMemo(
    () => collateral.reduce((s, c) => s + Number(c.market_value || 0), 0),
    [collateral]
  );
  const totalActiveCapacity = useMemo(
    () => sources.filter((s) => s.is_available).reduce((s, x) => s + Number(x.capacity || 0), 0),
    [sources]
  );

  const baseClosing = useMemo(() => {
    if (forecastClosing !== null) return forecastClosing;
    if (newestPos) return Number(newestPos.closing_balance);
    return totalAvailableLiquidity;
  }, [forecastClosing, newestPos, totalAvailableLiquidity]);

  const dailyInflows = newestPos ? Number(newestPos.total_inflows) : 0;
  const dailyOutflows = newestPos ? Number(newestPos.total_outflows) : 0;
  const validationErrors = useMemo(() => validateParameters(params), [params]);

  // All 3 scenarios computed with exact parity to backend/app/ml_engine/stress_classifier.py
  const scenarioMatrix = useMemo(() => {
    const keys: ScenarioKey[] = ["baseline", "moderate_stress", "severe_stress"];
    return keys.map((k) => {
      const preset = SCENARIO_PRESETS[k];
      const shock = k === scenario ? params.stressOutflow : preset.defaultShock;
      const inPct = k === scenario ? params.inflowDeltaPct : preset.inflowPct;
      const outPct = k === scenario ? params.outflowDeltaPct : preset.outflowPct;
      const adjusted = computeAdjustedClosingBalance({
        baseClosingBalance: baseClosing,
        dailyInflows,
        dailyOutflows,
        inflowDeltaPct: inPct,
        outflowDeltaPct: outPct,
      });
      return evaluateStressParity({
        scenarioKey: k,
        scenarioLabel: preset.label,
        projectedClosingBalance: adjusted,
        stressOutflow: shock,
        minimumBuffer: params.minimumBuffer,
        moderateBuffer: params.moderateBuffer,
        criticalBuffer: params.criticalBuffer,
        anomalyCount: anomalies.length,
      });
    });
  }, [scenario, params, baseClosing, dailyInflows, dailyOutflows, anomalies.length]);

  const activeStress = useMemo(
    () => scenarioMatrix.find((s) => s.scenarioKey === scenario) || scenarioMatrix[0],
    [scenarioMatrix, scenario]
  );

  // Run read-only WF3 funding comparison against live PostgreSQL inventory
  async function handleEvaluateAlternatives(overrideShortfall?: number) {
    if (validationErrors.length > 0) {
      setError(validationErrors[0]);
      return;
    }
    const shortfallToSolve = Math.max(0, overrideShortfall ?? activeStress.shortfall);
    setEvalBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = (await compareFunding({
        entity_id: selectedEntityId,
        required_funding: shortfallToSolve.toFixed(2),
        currency,
        evaluate_collateral: params.evaluateCollateral,
        max_settlement_lag_days: params.maxSettlementLagDays,
        min_maturity_days: params.minMaturityDays,
      })) as unknown as FundingCompareResponse;
      setCompareResp(res);
      setNotice(
        `Evaluated live WF3 MILP vs. Greedy allocation for ${formatCurrency(
          shortfallToSolve,
          currency
        )} shortfall (read-only; no database rows modified).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare funding alternatives.");
    } finally {
      setEvalBusy(false);
    }
  }

  // Trigger optional live WF2 ML forecast (deterministic ETS/ARIMA/XGBoost; zero LLM calls)
  async function handleRunForecast() {
    setForecastBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runForecast(selectedEntityId, params.horizonDays);
      const rows = (res.forecasts as Array<Record<string, string>> | undefined) || [];
      if (rows.length > 0) {
        const lastRow = rows[rows.length - 1];
        const predicted = Number(lastRow.predicted_balance);
        if (Number.isFinite(predicted)) {
          setForecastClosing(predicted);
          setForecastMeta(
            `${params.horizonDays}-day ML forecast ending ${lastRow.forecast_date} (run ${String(
              res.run_id || "latest"
            )})`
          );
          setNotice(
            `Loaded ${params.horizonDays}-day ML forecast closing balance (${formatCurrency(
              predicted,
              currency
            )}) as scenario baseline.`
          );
        }
      } else {
        setNotice("Forecast completed but returned no horizon rows.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "ML forecast execution failed.");
    } finally {
      setForecastBusy(false);
    }
  }

  // Optional explicit DB persistence for the active stress assessment
  async function handlePersistStress() {
    if (validationErrors.length > 0) {
      setError(validationErrors[0]);
      return;
    }
    setPersistBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runStressAssessment({
        entity_id: selectedEntityId,
        projected_closing_balance: activeStress.projectedClosingBalance.toFixed(2),
        stress_outflow: activeStress.stressOutflow.toFixed(2),
        minimum_buffer: params.minimumBuffer.toFixed(2),
        moderate_buffer: params.moderateBuffer.toFixed(2),
        critical_buffer: params.criticalBuffer.toFixed(2),
        currency,
        anomaly_count: anomalies.length,
      });
      setNotice(
        `Persisted WF2 stress assessment (${String(res.run_id || "recorded")}) to PostgreSQL.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to persist stress assessment.");
    } finally {
      setPersistBusy(false);
    }
  }

  // Auto-run initial read-only funding comparison once entity data loads (deterministic, zero LLM)
  useEffect(() => {
    if (!loading && sources.length > 0 && !compareResp && validationErrors.length === 0) {
      void handleEvaluateAlternatives(activeStress.shortfall);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, selectedEntityId, sources.length]);

  function selectScenario(next: ScenarioKey) {
    const preset = SCENARIO_PRESETS[next];
    setScenario(next);
    setCompareResp(null);
    setParams((prev) => ({
      ...prev,
      stressOutflow: preset.defaultShock,
      inflowDeltaPct: preset.inflowPct,
      outflowDeltaPct: preset.outflowPct,
    }));
  }

  function resetStudio() {
    setObjective("balance_cost_risk");
    setScenario("moderate_stress");
    setParams(DEFAULT_PARAMS);
    setForecastClosing(null);
    setForecastMeta(null);
    setCompareResp(null);
    setError(null);
    setNotice(null);
  }

  const decision = useMemo(
    () =>
      buildAndRankAlternatives({
        objective,
        stress: activeStress,
        compare: compareResp,
        sources,
        collateral,
      }),
    [objective, activeStress, compareResp, sources, collateral]
  );

  const scenarioChartData = scenarioMatrix.map((s) => ({
    scenario: s.scenarioLabel,
    "Stressed Balance": s.stressedBalance,
    "Minimum Buffer": s.minimumBuffer,
    Shortfall: s.shortfall,
  }));

  const altChartData = decision.alternatives.map((a) => ({
    name: a.label.replace(" (SciPy)", "").replace(" (Decimal)", "").replace(" (No New Funding)", ""),
    "Est. Cost": a.totalFundingCost,
    "Unmet Gap": a.unmetRequirement,
  }));

  const latestPersistedStrategy = strategies[0] || null;

  return (
    <AppShell
      title="Decision & Scenario Studio"
      breadcrumb="MoneyFlow / Decision & Scenario Intelligence"
    >
      {loading ? (
        <LoadingState message="Loading live accounts, positions, funding sources, and collateral…" />
      ) : (
        <div className="space-y-6">
          {/* Executive governance & provenance legend */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#DFD3EE] bg-[#F5F1FA]/60 px-4 py-2.5 text-xs text-[#344054]">
            <div className="flex items-center gap-2">
              <Scale className="h-4 w-4 shrink-0 text-[#5B2D90]" />
              <span>
                <strong>Deterministic Decision Support:</strong> Powered exclusively by Python
                engines — <strong>0 LLM / Groq calls</strong> required. Synthetic dataset only;
                not a live banking instruction.
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <ProvenanceTag type="Source Data" />
              <ProvenanceTag type="Forecast" />
              <ProvenanceTag type="Assumption" />
              <ProvenanceTag type="Calculated" />
            </div>
          </div>

          {error ? <ErrorState message={error} /> : null}
          {notice ? <NoticeBanner tone="info" message={notice} /> : null}
          {validationErrors.length > 0 ? (
            <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] px-4 py-3 text-xs text-[#B42318]">
              <p className="font-semibold">Parameter validation error(s):</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {validationErrors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Source Data Baseline Strip */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-lg border border-[#E4E7EC] bg-white p-4 shadow-soft">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  Available Liquidity
                </p>
                <ProvenanceTag type="Source Data" />
              </div>
              <p className="mt-2 text-xl font-semibold text-[#101828] tabular-nums">
                {formatCurrency(totalAvailableLiquidity, currency)}
              </p>
              <p className="mt-1 text-xs text-[#667085]">
                {accounts.length} active account(s)
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-4 shadow-soft">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  Baseline Closing Balance
                </p>
                <ProvenanceTag type={forecastClosing !== null ? "Forecast" : "Source Data"} />
              </div>
              <p className="mt-2 text-xl font-semibold text-[#101828] tabular-nums">
                {formatCurrency(baseClosing, currency)}
              </p>
              <p className="mt-1 truncate text-xs text-[#667085]">
                {forecastMeta ||
                  (newestPos
                    ? `Daily snapshot ${newestPos.as_of_date}`
                    : latestPos
                    ? `Snapshot ${latestPos.as_of_date}`
                    : "Derived from account balances")}
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-4 shadow-soft">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  Active Funding Capacity
                </p>
                <ProvenanceTag type="Source Data" />
              </div>
              <p className="mt-2 text-xl font-semibold text-[#101828] tabular-nums">
                {formatCurrency(totalActiveCapacity, currency)}
              </p>
              <p className="mt-1 text-xs text-[#667085]">
                {sources.filter((s) => s.is_available).length} of {sources.length} source(s) available
              </p>
            </div>

            <div className="rounded-lg border border-[#E4E7EC] bg-white p-4 shadow-soft">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  Eligible Collateral
                </p>
                <ProvenanceTag type="Source Data" />
              </div>
              <p className="mt-2 text-xl font-semibold text-[#101828] tabular-nums">
                {formatCurrency(totalEligibleCollateral, currency)}
              </p>
              <p className="mt-1 text-xs text-[#667085]">
                Market value: {formatCompactCurrency(totalMarketCollateral, currency)}
              </p>
            </div>
          </div>

          {/* A. Decision Objective */}
          <Panel
            title="A. Decision Objective"
            subtitle="Choose how the deterministic engine ranks feasible alternatives"
            action={
              <button type="button" onClick={resetStudio} className="mf-btn-secondary py-1.5">
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Studio
              </button>
            }
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {(Object.keys(OBJECTIVE_META) as DecisionObjective[]).map((key) => {
                const meta = OBJECTIVE_META[key];
                const active = objective === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setObjective(key)}
                    className={`rounded-lg border p-3.5 text-left transition-colors duration-150 ${
                      active
                        ? "border-[#5B2D90] bg-[#F5F1FA]/70 ring-1 ring-[#5B2D90]"
                        : "border-[#E4E7EC] bg-white hover:border-[#D0D5DD] hover:bg-[#F9FAFB]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`text-xs font-semibold ${
                          active ? "text-[#5B2D90]" : "text-[#101828]"
                        }`}
                      >
                        {meta.label}
                      </span>
                      {active ? <CheckCircle2 className="h-4 w-4 shrink-0 text-[#5B2D90]" /> : null}
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-[#667085]">
                      {meta.description}
                    </p>
                  </button>
                );
              })}
            </div>
          </Panel>

          {/* B. Scenario Selection */}
          <Panel
            title="B. Scenario Selection (WF2 Parity)"
            subtitle={`Evaluated deterministically using exact buffer hierarchy & ${anomalies.length} persisted anomaly record(s)`}
            action={<ProvenanceTag type="Calculated" />}
          >
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {scenarioMatrix.map((sc) => {
                const selected = sc.scenarioKey === scenario;
                const preset = SCENARIO_PRESETS[sc.scenarioKey];
                return (
                  <button
                    key={sc.scenarioKey}
                    type="button"
                    onClick={() => selectScenario(sc.scenarioKey)}
                    className={`flex flex-col rounded-lg border p-4 text-left transition-all duration-150 ${
                      selected
                        ? "border-[#5B2D90] bg-[#F5F1FA]/50 ring-1 ring-[#5B2D90]"
                        : "border-[#E4E7EC] bg-white hover:border-[#D0D5DD] hover:bg-[#F9FAFB]"
                    }`}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[#101828]">
                        {sc.scenarioLabel}
                      </span>
                      <StatusBadge label={sc.riskLevel} />
                    </div>
                    <p className="mt-1 text-[11px] text-[#667085]">{preset.description}</p>
                    <dl className="mt-4 grid w-full grid-cols-2 gap-3 border-t border-[#EAECF0] pt-3 text-xs">
                      <div>
                        <dt className="text-[#667085]">Stressed Balance</dt>
                        <dd className="mt-0.5 font-semibold text-[#101828] tabular-nums">
                          {formatCompactCurrency(sc.stressedBalance, currency)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#667085]">Shortfall</dt>
                        <dd
                          className={`mt-0.5 font-semibold tabular-nums ${
                            sc.shortfall > 0 ? "text-[#B42318]" : "text-[#067647]"
                          }`}
                        >
                          {formatCompactCurrency(sc.shortfall, currency)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#667085]">Outflow Shock</dt>
                        <dd className="mt-0.5 font-medium text-[#344054] tabular-nums">
                          {formatCompactCurrency(sc.stressOutflow, currency)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#667085]">Trigger WF3</dt>
                        <dd className="mt-0.5 font-medium text-[#344054]">
                          {sc.triggerWf3 ? "Yes" : "Monitor"}
                        </dd>
                      </div>
                    </dl>
                  </button>
                );
              })}
            </div>
          </Panel>

          {/* C. Supported Decision Parameters */}
          <Panel
            title="C. Scenario Assumptions & Engine Constraints"
            subtitle="Only parameters processed directly by WF2 (stress classifier / ML forecast) and WF3 (MILP solver)"
            action={<ProvenanceTag type="Assumption" />}
          >
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Minimum Liquidity Buffer ({currency})
                </label>
                <MoneyInput
                  currency={currency}
                  value={params.minimumBuffer}
                  onChange={(v) => setParams((p) => ({ ...p, minimumBuffer: v }))}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Moderate Buffer ({currency})
                </label>
                <MoneyInput
                  currency={currency}
                  value={params.moderateBuffer}
                  onChange={(v) => setParams((p) => ({ ...p, moderateBuffer: v }))}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Critical Buffer ({currency})
                </label>
                <MoneyInput
                  currency={currency}
                  value={params.criticalBuffer}
                  onChange={(v) => setParams((p) => ({ ...p, criticalBuffer: v }))}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Stress Outflow Shock ({currency})
                </label>
                <MoneyInput
                  currency={currency}
                  value={params.stressOutflow}
                  onChange={(v) => setParams((p) => ({ ...p, stressOutflow: v }))}
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Inflow Adjustment (% of latest daily)
                </label>
                <input
                  type="number"
                  min={-90}
                  max={100}
                  step={1}
                  value={params.inflowDeltaPct}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, inflowDeltaPct: Number(e.target.value) }))
                  }
                  className="mf-input w-full tabular-nums"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Outflow Adjustment (% of latest daily)
                </label>
                <input
                  type="number"
                  min={-90}
                  max={200}
                  step={1}
                  value={params.outflowDeltaPct}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, outflowDeltaPct: Number(e.target.value) }))
                  }
                  className="mf-input w-full tabular-nums"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Analysis Horizon (days)
                </label>
                <select
                  value={params.horizonDays}
                  onChange={(e) =>
                    setParams((p) => ({
                      ...p,
                      horizonDays: Number(e.target.value) as 1 | 3 | 7 | 14,
                    }))
                  }
                  className="mf-select w-full"
                >
                  <option value={1}>1 day</option>
                  <option value={3}>3 days</option>
                  <option value={7}>7 days</option>
                  <option value={14}>14 days</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Max Settlement Lag (days, optional)
                </label>
                <input
                  type="number"
                  min={0}
                  placeholder="No limit"
                  value={params.maxSettlementLagDays ?? ""}
                  onChange={(e) =>
                    setParams((p) => ({
                      ...p,
                      maxSettlementLagDays: e.target.value === "" ? null : Number(e.target.value),
                    }))
                  }
                  className="mf-input w-full tabular-nums"
                />
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-end gap-4 border-t border-[#EAECF0] pt-4">
              <div className="w-56">
                <label className="mb-1 block text-xs font-medium text-[#344054]">
                  Min Maturity (days, optional)
                </label>
                <input
                  type="number"
                  min={0}
                  placeholder="No minimum"
                  value={params.minMaturityDays ?? ""}
                  onChange={(e) =>
                    setParams((p) => ({
                      ...p,
                      minMaturityDays: e.target.value === "" ? null : Number(e.target.value),
                    }))
                  }
                  className="mf-input w-full tabular-nums"
                />
              </div>

              <label className="flex items-center gap-2 pb-2 text-xs font-medium text-[#344054]">
                <input
                  type="checkbox"
                  checked={params.evaluateCollateral}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, evaluateCollateral: e.target.checked }))
                  }
                  className="h-3.5 w-3.5 rounded border-[#D0D5DD] accent-[#5B2D90]"
                />
                Enforce collateral haircuts (WF3 MILP)
              </label>

              <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
                <button
                  type="button"
                  onClick={handleRunForecast}
                  disabled={forecastBusy}
                  className="mf-btn-secondary"
                >
                  {forecastBusy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <TrendingUp className="h-3.5 w-3.5" />
                  )}
                  Run ML Forecast ({params.horizonDays}d)
                </button>
                <button
                  type="button"
                  onClick={handlePersistStress}
                  disabled={persistBusy || validationErrors.length > 0}
                  className="mf-btn-brand-outline"
                >
                  {persistBusy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Save className="h-3.5 w-3.5" />
                  )}
                  Save WF2 Stress
                </button>
                <button
                  type="button"
                  onClick={() => handleEvaluateAlternatives()}
                  disabled={evalBusy || validationErrors.length > 0}
                  className="mf-btn-primary"
                >
                  {evalBusy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Play className="h-3.5 w-3.5" />
                  )}
                  Evaluate Alternatives
                </button>
              </div>
            </div>
          </Panel>

          {/* D. Executive Recommendation & Deterministic Explainability */}
          <Panel
            title="D. Recommended Alternative & Deterministic Rationale"
            subtitle={`Objective: ${OBJECTIVE_META[objective].label} · Scenario: ${activeStress.scenarioLabel}`}
            action={<ProvenanceTag type="Calculated" />}
          >
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
              <div className="rounded-lg border border-[#DFD3EE] bg-[#F5F1FA]/55 p-4 xl:col-span-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#5B2D90]">
                    {decision.recommended.tiedWithTop ? "Top Ranked (Tied)" : "Top Ranked Recommendation"}
                  </span>
                  <StatusBadge
                    label={
                      decision.recommended.feasible
                        ? "recommended"
                        : "escalation_required"
                    }
                  />
                </div>
                <p className="mt-1 text-[10px] font-medium text-[#667085]">
                  Algorithmic recommendation — awaiting human approval in WF4
                </p>
                <h3 className="mt-2 text-base font-semibold text-[#101828]">
                  {decision.recommended.label}
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-[#344054]">
                  {decision.explanation.whyBest}
                </p>

                <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-[#DFD3EE] pt-3 text-xs">
                  <div>
                    <dt className="text-[#667085]">Post-Funding Balance</dt>
                    <dd className="mt-0.5 font-semibold text-[#101828] tabular-nums">
                      {formatCompactCurrency(
                        decision.recommended.projectedPostFundingBalance,
                        currency
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#667085]">Estimated Cost</dt>
                    <dd className="mt-0.5 font-semibold text-[#101828] tabular-nums">
                      {formatCurrency(decision.recommended.totalFundingCost, currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#667085]">Remaining Shortfall</dt>
                    <dd
                      className={`mt-0.5 font-semibold tabular-nums ${
                        decision.recommended.remainingShortfall > 0
                          ? "text-[#B42318]"
                          : "text-[#067647]"
                      }`}
                    >
                      {formatCurrency(decision.recommended.remainingShortfall, currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#667085]">Buffer Compliant</dt>
                    <dd className="mt-0.5 font-semibold text-[#101828]">
                      {decision.recommended.bufferCompliant ? "Yes" : "No"}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:col-span-2">
                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                  <h4 className="text-xs font-semibold text-[#101828]">Active Constraints</h4>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#475467]">
                    {decision.explanation.constraintsActive.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                  <h4 className="text-xs font-semibold text-[#101828]">Key Trade-Offs</h4>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#475467]">
                    {decision.explanation.tradeOffs.map((t, idx) => (
                      <li key={idx}>{t}</li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-3.5">
                  <h4 className="text-xs font-semibold text-[#101828]">Assumptions Influencing Result</h4>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#475467]">
                    {decision.explanation.assumptions.map((a, idx) => (
                      <li key={idx}>{a}</li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-lg border border-[#FEDF89] bg-[#FFFAEB] p-3.5">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold text-[#B54708]">
                    <AlertCircle className="h-3.5 w-3.5" />
                    When This Becomes Unsuitable
                  </h4>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#93370D]">
                    {decision.explanation.unsuitableWhen.map((u, idx) => (
                      <li key={idx}>{u}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </Panel>

          {/* E. Side-by-Side Alternative Comparison Table */}
          <Panel
            title="E. Alternative Comparison Matrix"
            subtitle="Live deterministic outputs from Hold Cash baseline and WF3 POST /api/v1/funding/compare"
            action={
              latestPersistedStrategy ? (
                <span className="text-[11px] text-[#667085]">
                  Latest persisted WF3: <code className="font-mono text-[#5B2D90]">{latestPersistedStrategy.strategy_id}</code>
                </span>
              ) : null
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-xs">
                <thead>
                  <tr className="mf-table-head">
                    <th className="px-3 py-2.5">Alternative</th>
                    <th className="px-3 py-2.5">Type</th>
                    <th className="px-3 py-2.5 text-right">Post-Funding Balance</th>
                    <th className="px-3 py-2.5 text-right">Allocated</th>
                    <th className="px-3 py-2.5 text-right">Unmet Gap</th>
                    <th className="px-3 py-2.5 text-right">Est. Cost</th>
                    <th className="px-3 py-2.5 text-right">Wtd. Maturity</th>
                    <th className="px-3 py-2.5">Collateral</th>
                    <th className="px-3 py-2.5">Buffer</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAECF0]">
                  {decision.alternatives.map((alt) => (
                    <tr
                      key={alt.id}
                      className={
                        alt.recommended
                          ? "bg-[#F5F1FA]/50"
                          : "hover:bg-[#F9FAFB]"
                      }
                    >
                      <td className="px-3 py-3 font-semibold text-[#101828]">
                        <div className="flex flex-wrap items-center gap-2">
                          <span>{alt.label}</span>
                          {alt.recommended ? (
                            <span className="rounded bg-[#5B2D90] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                              {alt.tiedWithTop ? "Tied #1" : "Recommended"}
                            </span>
                          ) : alt.tiedWithTop ? (
                            <span className="rounded border border-[#DFD3EE] bg-[#F5F1FA] px-1.5 py-0.5 text-[10px] font-semibold text-[#5B2D90]">
                              Tied #1
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <ProvenanceTag type={alt.provenance} />
                      </td>
                      <td className="px-3 py-3 text-right font-medium text-[#101828] tabular-nums">
                        {formatCurrency(alt.projectedPostFundingBalance, currency)}
                      </td>
                      <td className="px-3 py-3 text-right text-[#344054] tabular-nums">
                        {formatCurrency(alt.allocatedAmount, currency)}
                      </td>
                      <td
                        className={`px-3 py-3 text-right font-medium tabular-nums ${
                          alt.unmetRequirement > 0 ? "text-[#B42318]" : "text-[#067647]"
                        }`}
                      >
                        {formatCurrency(alt.unmetRequirement, currency)}
                      </td>
                      <td className="px-3 py-3 text-right font-semibold text-[#101828] tabular-nums">
                        {formatCurrency(alt.totalFundingCost, currency)}
                      </td>
                      <td className="px-3 py-3 text-right text-[#475467] tabular-nums">
                        {alt.weightedMaturityDays !== null ? `${alt.weightedMaturityDays}d` : "—"}
                      </td>
                      <td className="px-3 py-3 text-[#475467]">{alt.collateralStatus}</td>
                      <td className="px-3 py-3">
                        <StatusBadge label={alt.bufferCompliant ? "ok" : "high"} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {decision.recommended.allocations.length > 0 ? (
              <div className="mt-5 border-t border-[#EAECF0] pt-4">
                <h4 className="mb-2.5 text-xs font-semibold text-[#101828]">
                  Recommended Allocation Breakdown ({decision.recommended.label})
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[540px] text-left text-xs">
                    <thead>
                      <tr className="mf-table-head">
                        <th className="px-3 py-2">Source ID</th>
                        <th className="px-3 py-2">Source Name</th>
                        <th className="px-3 py-2 text-right">Allocated</th>
                        <th className="px-3 py-2 text-right">Unit Cost</th>
                        <th className="px-3 py-2 text-right">Est. Cost</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EAECF0]">
                      {decision.recommended.allocations.map((a) => (
                        <tr key={a.source_id} className="hover:bg-[#F9FAFB]">
                          <td className="px-3 py-2 font-mono text-[11px] font-semibold text-[#5B2D90]">
                            {a.source_id}
                          </td>
                          <td className="px-3 py-2 text-[#101828]">{a.source_name || "—"}</td>
                          <td className="px-3 py-2 text-right font-medium text-[#101828] tabular-nums">
                            {formatCurrency(getAllocationAmount(a), currency)}
                          </td>
                          <td className="px-3 py-2 text-right text-[#475467] tabular-nums">
                            {a.unit_cost ? `${(Number(a.unit_cost) * 100).toFixed(2)}%` : "—"}
                          </td>
                          <td className="px-3 py-2 text-right text-[#344054] tabular-nums">
                            {a.estimated_cost ? formatCurrency(a.estimated_cost, currency) : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
          </Panel>

          {/* F. Scenario Impact & Alternative Comparison Charts */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Panel
              title="Scenario Impact Analysis"
              subtitle="Stressed closing balance vs. minimum buffer threshold"
            >
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={scenarioChartData}
                    margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                    <XAxis
                      dataKey="scenario"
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
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                    <ReferenceLine
                      y={params.minimumBuffer}
                      stroke="#B42318"
                      strokeDasharray="4 4"
                      label={{
                        value: "Min Buffer",
                        position: "insideTopRight",
                        fill: "#B42318",
                        fontSize: 10,
                      }}
                    />
                    <Bar
                      dataKey="Stressed Balance"
                      fill="#5B2D90"
                      radius={[3, 3, 0, 0]}
                    />
                    <Bar dataKey="Shortfall" fill="#DC2626" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            <Panel
              title="Alternative Cost vs. Unmet Gap"
              subtitle="Side-by-side funding trade-off comparison"
            >
              {altChartData.length === 0 ? (
                <EmptyState message="Evaluate alternatives to populate comparison chart." />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={altChartData}
                      margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#EAECF0" vertical={false} />
                      <XAxis
                        dataKey="name"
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
                      <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                      <Bar dataKey="Est. Cost" fill="#2E6DA4" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="Unmet Gap" fill="#D97706" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Panel>
          </div>

          {/* G. Assumptions, Methodology & Disclaimer */}
          <div className="flex flex-col gap-3 rounded-lg border border-[#E4E7EC] bg-white p-4 text-xs text-[#475467] shadow-soft sm:flex-row sm:items-start">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#5B2D90]" />
            <div className="space-y-1 leading-relaxed">
              <p className="font-semibold text-[#101828]">
                Governance &amp; Limitations Notice
              </p>
              <p>
                Recommendations generated in this Studio are deterministic decision-support outputs
                derived from the configured synthetic dataset (<code>is_synthetic=true</code>),
                existing WF2 stress classification rules, and WF3 SciPy MILP / Decimal Greedy
                solvers. Scenario sessions are temporary in the browser unless you explicitly click{" "}
                <strong>Save WF2 Stress</strong>. No approval, collateral pledge, or live banking
                transfer is executed from this workspace.
              </p>
              <p className="flex items-center gap-1.5 text-[11px] text-[#667085]">
                <Info className="h-3.5 w-3.5" />
                To submit an approved funding action into governance, use{" "}
                <a href="/funding" className="font-semibold text-[#5B2D90] underline">
                  Funding Optimisation (WF3)
                </a>{" "}
                and{" "}
                <a href="/treasury" className="font-semibold text-[#5B2D90] underline">
                  Treasury Actions (WF4)
                </a>
                .
              </p>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
