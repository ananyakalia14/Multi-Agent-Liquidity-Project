"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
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

export default function StressPage() {
  const { selectedEntityId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [horizon, setHorizon] = useState<1 | 3 | 7 | 14>(7);
  const [forecast, setForecast] = useState<Record<string, unknown> | null>(null);
  const [forecastBusy, setForecastBusy] = useState(false);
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
    setError(null);
    try {
      await runAnomalyDetection(selectedEntityId);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Anomaly detection failed");
    }
  }

  const forecastRows = (forecast?.forecasts as Array<Record<string, string>> | undefined) || [];
  const evalInflows = (forecast?.evaluation_metrics as Record<string, { candidates?: Record<string, { metrics?: Record<string, number> }> }> | undefined)?.inflows?.candidates;

  return (
    <AppShell
      title="Stress Intelligence"
      breadcrumb="LiquidityOS / Stress Intelligence"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <Panel
            title="ML Liquidity Forecasting (ETS / ARIMA / XGBoost vs Naive)"
            subtitle="Evaluated chronologically on PostgreSQL daily history"
            action={
              <div className="flex items-center gap-2">
                <select
                  value={horizon}
                  onChange={(e) => setHorizon(Number(e.target.value) as 1 | 3 | 7 | 14)}
                  className="rounded border border-[#E3E8EF] bg-white px-2 py-1 text-xs"
                >
                  <option value={1}>1 day</option>
                  <option value={3}>3 days</option>
                  <option value={7}>7 days</option>
                  <option value={14}>14 days</option>
                </select>
                <button
                  onClick={handleRunForecast}
                  disabled={forecastBusy}
                  className="rounded bg-[#14243A] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E3350] disabled:opacity-60"
                >
                  {forecastBusy ? "Training & Evaluating…" : "Run Forecast"}
                </button>
              </div>
            }
          >
            {forecastRows.length === 0 ? (
              <EmptyState message="Click 'Run Forecast' to execute live ETS, ARIMA, and XGBoost evaluation." />
            ) : (
              <div className="space-y-4">
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={forecastRows.map((r) => ({
                        date: r.forecast_date,
                        inflows: Number(r.predicted_inflows),
                        outflows: Number(r.predicted_outflows),
                        balance: Number(r.predicted_balance),
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E3E8EF" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748B" }} />
                      <YAxis
                        tick={{ fontSize: 11, fill: "#64748B" }}
                        tickFormatter={(v) => formatCompactCurrency(v)}
                      />
                      <Tooltip formatter={(val: number) => formatCurrency(val)} />
                      <Line type="monotone" dataKey="inflows" stroke="#16845B" strokeWidth={2} name="Predicted Inflows" />
                      <Line type="monotone" dataKey="outflows" stroke="#C54848" strokeWidth={2} name="Predicted Outflows" />
                      <Line type="monotone" dataKey="balance" stroke="#14243A" strokeWidth={2} name="Projected Balance" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {evalInflows ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                          <th className="pb-2 font-medium">Candidate Model (Inflows)</th>
                          <th className="pb-2 text-right font-medium">MAE</th>
                          <th className="pb-2 text-right font-medium">RMSE</th>
                          <th className="pb-2 text-right font-medium">WAPE %</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E3E8EF]">
                        {Object.entries(evalInflows).map(([name, info]) => (
                          <tr key={name}>
                            <td className="py-2 font-medium">{name}</td>
                            <td className="py-2 text-right tabular-nums">
                              {info.metrics?.mae?.toLocaleString() ?? "—"}
                            </td>
                            <td className="py-2 text-right tabular-nums">
                              {info.metrics?.rmse?.toLocaleString() ?? "—"}
                            </td>
                            <td className="py-2 text-right tabular-nums">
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
            subtitle="Statistical anomalies do not establish confirmed fraud."
            action={
              <button
                onClick={handleRunAnomalies}
                className="rounded border border-[#14243A] px-3 py-1.5 text-xs font-medium text-[#14243A] hover:bg-slate-50"
              >
                Run Anomaly Detection
              </button>
            }
          >
            {anomalies.length === 0 ? (
              <EmptyState message="No anomaly records persisted yet." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Date</th>
                      <th className="pb-2 font-medium">Type</th>
                      <th className="pb-2 font-medium">Severity</th>
                      <th className="pb-2 text-right font-medium">Score</th>
                      <th className="pb-2 text-right font-medium">Observed</th>
                      <th className="pb-2 font-medium">Explanation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {anomalies.slice(0, 20).map((a) => (
                      <tr key={a.anomaly_id}>
                        <td className="py-2">{a.detected_date}</td>
                        <td className="py-2 font-medium">{a.anomaly_type}</td>
                        <td className="py-2">
                          <StatusBadge label={a.severity} />
                        </td>
                        <td className="py-2 text-right font-mono">{a.score || "—"}</td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(a.observed_amount, a.currency)}
                        </td>
                        <td className="py-2 text-[#64748B]">{a.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Stress Assessments & Model Registry" subtitle={`${models.length} model versions persisted`}>
            {assessments.length === 0 ? (
              <EmptyState message="No stress assessments recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Run ID</th>
                      <th className="pb-2 font-medium">Risk Level</th>
                      <th className="pb-2 text-right font-medium">Stressed Balance</th>
                      <th className="pb-2 text-right font-medium">Shortfall</th>
                      <th className="pb-2 font-medium">Trigger WF3</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {assessments.slice(0, 10).map((s) => (
                      <tr key={s.assessment_id}>
                        <td className="py-2 font-mono text-[11px]">{s.run_id}</td>
                        <td className="py-2">
                          <StatusBadge label={s.risk_level} />
                        </td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(s.stressed_balance, s.currency)}
                        </td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(s.shortfall, s.currency)}
                        </td>
                        <td className="py-2">{s.trigger_wf3 ? "Yes" : "No"}</td>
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
