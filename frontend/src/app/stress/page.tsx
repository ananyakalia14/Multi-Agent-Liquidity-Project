"use client";

import { useEffect, useState } from "react";
import { Loader2, Play } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
  KpiCard,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import {
  fetchAnomalies,
  fetchModels,
  fetchStressAssessments,
  runAnomalyDetection,
  runForecast,
} from "@/lib/api";
import { formatCompactCurrency, formatCurrency } from "@/lib/formatting";
import type { AnomalyRecord, ModelVersion, StressAssessment } from "@/types";

const TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  borderColor: "#E4E7EC",
  boxShadow: "0 4px 12px rgba(16, 24, 40, 0.08)",
};

export default function StressPage() {
  const { selectedEntityId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [horizon, setHorizon] = useState<1 | 3 | 7 | 14>(7);
  const [forecast, setForecast] = useState<Record<string, unknown> | null>(null);
  const [forecastBusy, setForecastBusy] = useState(false);
  const [anomalyBusy, setAnomalyBusy] = useState(false);
  const [anomalies, setAnomalies] = useState<AnomalyRecord[]>([]);
  const [models, setModels] = useState<ModelVersion[]>([]);
  const [assessments, setAssessments] = useState<StressAssessment[]>([]);

  function reload() {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchAnomalies(selectedEntityId),
      fetchModels(),
      fetchStressAssessments(selectedEntityId),
    ])
      .then(([anm, mod, str]) => {
        setAnomalies(anm);
        setModels(mod);
        setAssessments(str);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load stress data"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    reload();
  }, [selectedEntityId]);

  async function handleRunForecast() {
    setForecastBusy(true);
    setError(null);
    try {
      const res = await runForecast(selectedEntityId, horizon);
      setForecast(res);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Forecast run failed");
    } finally {
      setForecastBusy(false);
    }
  }

  async function handleRunAnomalies() {
    setAnomalyBusy(true);
    setError(null);
    try {
      await runAnomalyDetection(selectedEntityId);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Anomaly detection failed");
    } finally {
      setAnomalyBusy(false);
    }
  }

  const forecastRows = (forecast?.forecasts as Array<Record<string, string>> | undefined) || [];
  const evalInflows = (
    forecast?.evaluation_metrics as
      | Record<string, { candidates?: Record<string, { metrics?: Record<string, number> }> }>
      | undefined
  )?.inflows?.candidates;

  const latestStress = assessments[0];
  const highAnomalies = anomalies.filter(
    (a) => a.severity === "high" || a.severity === "critical"
  ).length;

  return (
    <AppShell
      title="Stress Intelligence"
      breadcrumb="MoneyFlow / WF2 — Stress Intelligence"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <KpiCard
              title="Latest Stress Classification"
              value={latestStress ? latestStress.risk_level.toUpperCase() : "—"}
              subtitle={
                latestStress
                  ? `Stressed balance: ${formatCurrency(latestStress.stressed_balance, latestStress.currency)}`
                  : "No stress assessment recorded"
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
              title="Detected Anomalies"
              value={String(anomalies.length)}
              subtitle={`${highAnomalies} high / critical severity`}
              tone={highAnomalies > 0 ? "warning" : "success"}
            />
            <KpiCard
              title="Registered ML Models"
              value={String(models.length)}
              subtitle="ETS, ARIMA & XGBoost model versions"
            />
          </div>

          <Panel
            title="ML Liquidity Forecasting (ETS / ARIMA / XGBoost vs Naive)"
            subtitle="Evaluated chronologically on PostgreSQL daily history"
            action={
              <>
                <select
                  value={horizon}
                  onChange={(e) => setHorizon(Number(e.target.value) as 1 | 3 | 7 | 14)}
                  className="mf-select py-1.5"
                >
                  <option value={1}>1-day horizon</option>
                  <option value={3}>3-day horizon</option>
                  <option value={7}>7-day horizon</option>
                  <option value={14}>14-day horizon</option>
                </select>
                <button
                  onClick={handleRunForecast}
                  disabled={forecastBusy}
                  className="mf-btn-primary"
                >
                  {forecastBusy ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Training…
                    </>
                  ) : (
                    <>
                      <Play className="h-3.5 w-3.5" />
                      Run Forecast
                    </>
                  )}
                </button>
              </>
            }
          >
            {forecastRows.length === 0 ? (
              <EmptyState message="Select a horizon and click 'Run Forecast' to execute live ETS, ARIMA, and XGBoost evaluation." />
            ) : (
              <div className="space-y-5">
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      margin={{ top: 8, right: 16, left: 4, bottom: 4 }}
                      data={forecastRows.map((r) => ({
                        date: r.forecast_date,
                        inflows: Number(r.predicted_inflows),
                        outflows: Number(r.predicted_outflows),
                        balance: Number(r.predicted_balance),
                      }))}
                    >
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
                        tickFormatter={(v) => formatCompactCurrency(v)}
                      />
                      <Tooltip
                        formatter={(val: number) => formatCurrency(val)}
                        contentStyle={TOOLTIP_STYLE}
                      />
                      <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
                      <Line
                        type="monotone"
                        dataKey="balance"
                        stroke="#5B2D90"
                        strokeWidth={2.5}
                        dot={{ r: 3 }}
                        name="Projected Balance"
                      />
                      <Line
                        type="monotone"
                        dataKey="inflows"
                        stroke="#0E8A5E"
                        strokeWidth={2}
                        dot={{ r: 2.5 }}
                        name="Predicted Inflows"
                      />
                      <Line
                        type="monotone"
                        dataKey="outflows"
                        stroke="#DC2626"
                        strokeWidth={2}
                        strokeDasharray="4 3"
                        dot={{ r: 2.5 }}
                        name="Predicted Outflows"
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {evalInflows ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[460px] text-left text-xs">
                      <thead>
                        <tr className="mf-table-head">
                          <th className="px-3 py-2.5">Candidate Model (Inflows)</th>
                          <th className="px-3 py-2.5 text-right">MAE</th>
                          <th className="px-3 py-2.5 text-right">RMSE</th>
                          <th className="px-3 py-2.5 text-right">WAPE %</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#EAECF0]">
                        {Object.entries(evalInflows).map(([name, info]) => (
                          <tr key={name} className="hover:bg-[#F9FAFB]">
                            <td className="px-3 py-2.5 font-semibold text-[#101828]">{name}</td>
                            <td className="px-3 py-2.5 text-right text-[#344054] tabular-nums">
                              {info.metrics?.mae?.toLocaleString() ?? "—"}
                            </td>
                            <td className="px-3 py-2.5 text-right text-[#344054] tabular-nums">
                              {info.metrics?.rmse?.toLocaleString() ?? "—"}
                            </td>
                            <td className="px-3 py-2.5 text-right font-medium text-[#5B2D90] tabular-nums">
                              {info.metrics?.wape_pct !== undefined
                                ? `${info.metrics.wape_pct.toFixed(2)}%`
                                : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : null}
              </div>
            )}
          </Panel>

          <AgentExecutionPanel
            title="Stress Intelligence Agent (WF2)"
            endpoint="/agents/stress/run"
            defaultPrompt="Retrieve the latest liquidity forecast, anomalies, and stress assessment and summarize key risks."
          />

          <Panel
            title="Isolation Forest Anomaly Explorer"
            subtitle="Statistical outliers only — does not establish confirmed fraud"
            action={
              <button
                onClick={handleRunAnomalies}
                disabled={anomalyBusy}
                className="mf-btn-brand-outline"
              >
                {anomalyBusy ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Scanning…
                  </>
                ) : (
                  "Run Anomaly Detection"
                )}
              </button>
            }
          >
            {anomalies.length === 0 ? (
              <EmptyState message="No anomaly records persisted yet." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[740px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Date</th>
                      <th className="px-3 py-2.5">Type</th>
                      <th className="px-3 py-2.5">Severity</th>
                      <th className="px-3 py-2.5 text-right">Score</th>
                      <th className="px-3 py-2.5 text-right">Observed Amount</th>
                      <th className="px-3 py-2.5">Explanation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {anomalies.slice(0, 20).map((a) => (
                      <tr key={a.anomaly_id} className="align-top hover:bg-[#F9FAFB]">
                        <td className="whitespace-nowrap px-3 py-3 text-[#475467] tabular-nums">
                          {a.detected_date}
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 font-medium text-[#101828]">
                          {a.anomaly_type}
                        </td>
                        <td className="px-3 py-3">
                          <StatusBadge label={a.severity} />
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-[11px] text-[#344054]">
                          {a.score || "—"}
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 text-right font-medium text-[#101828] tabular-nums">
                          {formatCurrency(a.observed_amount, a.currency)}
                        </td>
                        <td className="max-w-sm px-3 py-3 leading-relaxed text-[#475467]">
                          {a.description}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel
            title="Stress Assessments & Scenario Outcomes"
            subtitle={`${models.length} model versions persisted in registry`}
          >
            {assessments.length === 0 ? (
              <EmptyState message="No stress assessments recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[600px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Run ID</th>
                      <th className="px-3 py-2.5">Risk Level</th>
                      <th className="px-3 py-2.5 text-right">Stressed Balance</th>
                      <th className="px-3 py-2.5 text-right">Shortfall</th>
                      <th className="px-3 py-2.5">Trigger WF3</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {assessments.slice(0, 10).map((s) => (
                      <tr key={s.assessment_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#344054]">
                          {s.run_id}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge label={s.risk_level} />
                        </td>
                        <td className="px-3 py-2.5 text-right font-medium text-[#101828] tabular-nums">
                          {formatCurrency(s.stressed_balance, s.currency)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-medium text-[#B42318] tabular-nums">
                          {formatCurrency(s.shortfall, s.currency)}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge label={s.trigger_wf3 ? "warning" : "ok"} />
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
