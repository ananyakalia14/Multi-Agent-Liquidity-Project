"use client";

import { useEffect, useState } from "react";
import { ChevronRight, Loader2, Play } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { StructuredOutput } from "@/components/shared/StructuredOutput";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import {
  fetchAgentiQXHealth,
  fetchOrchestrationRuns,
  fetchWorkflowExecutions,
  startOrchestration,
  type OrchestrationRunDTO,
} from "@/lib/api";
import { useAuth } from "@/lib/auth/AuthContext";
import { useLlmProviderLabel } from "@/lib/api/useLlmProviderLabel";
import { formatTimestamp } from "@/lib/formatting";
import type { WorkflowExecution } from "@/types";

const WF_LABELS: Record<string, { short: string; title: string }> = {
  wf1: { short: "WF1", title: "Liquidity Position" },
  wf2: { short: "WF2", title: "Stress Intelligence" },
  wf3: { short: "WF3", title: "Funding Allocation" },
  wf4: { short: "WF4", title: "Treasury Simulation" },
};

export default function WorkflowsPage() {
  const { session, selectedEntityId } = useAuth();
  const providerInfo = useLlmProviderLabel();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [orchRuns, setOrchRuns] = useState<OrchestrationRunDTO[]>([]);
  const [health, setHealth] = useState<string>("unknown");
  const [selected, setSelected] = useState<unknown | null>(null);
  const [selectedTitle, setSelectedTitle] = useState<string>("");
  const [mode, setMode] = useState<"analyse_only" | "funding_analysis" | "prepare_approval">(
    "funding_analysis"
  );
  const [includeLLM, setIncludeLLM] = useState(false);
  const [running, setRunning] = useState(false);

  function reload() {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchWorkflowExecutions(),
      fetchAgentiQXHealth(),
      fetchOrchestrationRuns(selectedEntityId),
    ])
      .then(([execs, h, runs]) => {
        setExecutions(execs);
        setHealth(h.status);
        setOrchRuns(runs);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load workflows"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    reload();
  }, [selectedEntityId]);

  async function handleStartOrch() {
    setRunning(true);
    setError(null);
    try {
      const res = await startOrchestration({
        entity_id: selectedEntityId,
        mode,
        include_agent_explanations: includeLLM,
      });
      setSelected(res);
      setSelectedTitle(`Orchestration ${res.orchestration_run_id}`);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Orchestration failed");
    } finally {
      setRunning(false);
    }
  }

  const pipelineStages = ["wf1", "wf2", "wf3", "wf4"] as const;

  return (
    <AppShell title="Workflow Monitoring" breadcrumb="MoneyFlow / Workflow Monitoring">
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          {/* Visual WF1 -> WF2 -> WF3 -> WF4 pipeline overview */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {pipelineStages.map((key, idx) => {
              const wfExecs = executions.filter((e) => e.workflow_key === key);
              const passed = wfExecs.filter((e) => e.status === "completed").length;
              const failed = wfExecs.length - passed;
              const latest = wfExecs[0];
              return (
                <div
                  key={key}
                  className="relative flex flex-col justify-between rounded-lg border border-[#E4E7EC] bg-white p-4 shadow-soft"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="inline-flex items-center gap-1 rounded bg-[#F5F1FA] px-1.5 py-0.5 text-[10px] font-semibold text-[#5B2D90]">
                        {WF_LABELS[key].short}
                        {idx < 3 ? <ChevronRight className="h-3 w-3 opacity-60" /> : null}
                      </span>
                      <h3 className="mt-1.5 text-sm font-semibold text-[#101828]">
                        {WF_LABELS[key].title}
                      </h3>
                    </div>
                    <StatusBadge label={latest?.status || "untested"} />
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-[#EAECF0] pt-3 text-xs">
                    <div>
                      <dt className="text-[#667085]">Cloud Runs</dt>
                      <dd className="mt-0.5 font-semibold text-[#101828] tabular-nums">
                        {wfExecs.length}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#667085]">Pass / Fail</dt>
                      <dd className="mt-0.5 font-semibold text-[#101828] tabular-nums">
                        {passed} / {failed}
                      </dd>
                    </div>
                  </dl>
                  <p className="mt-2 text-[11px] text-[#667085]">
                    Last: {latest ? formatTimestamp(latest.created_at) : "Never executed"}
                  </p>
                </div>
              );
            })}
          </div>

          <Panel
            title="Central Multi-Agent Orchestrator"
            subtitle={`Deterministic WF1 → WF2 → WF3 → WF4 state machine · ${providerInfo.displayLabel} (optional)`}
          >
            {!session ? (
              <p className="text-xs text-[#667085]">
                Sign in at{" "}
                <a href="/login" className="font-semibold text-[#5B2D90] underline">
                  /login
                </a>{" "}
                to launch an orchestration run.
              </p>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as typeof mode)}
                  className="mf-select"
                >
                  <option value="analyse_only">analyse_only (WF1 + WF2)</option>
                  <option value="funding_analysis">funding_analysis (WF1 + WF2 + WF3)</option>
                  <option value="prepare_approval">prepare_approval (WF1–WF4 pending)</option>
                </select>
                <label className="flex items-center gap-2 text-xs font-medium text-[#344054]">
                  <input
                    type="checkbox"
                    checked={includeLLM}
                    onChange={(e) => setIncludeLLM(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-[#D0D5DD] accent-[#5B2D90]"
                  />
                  {providerInfo.commentaryLabel}
                </label>
                <button
                  onClick={handleStartOrch}
                  disabled={running}
                  className="mf-btn-primary"
                >
                  {running ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Running Orchestration…
                    </>
                  ) : (
                    <>
                      <Play className="h-3.5 w-3.5" />
                      Start Orchestration
                    </>
                  )}
                </button>
              </div>
            )}

            {orchRuns.length > 0 ? (
              <div className="mt-5 overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Run ID</th>
                      <th className="px-3 py-2.5">Mode</th>
                      <th className="px-3 py-2.5">State</th>
                      <th className="px-3 py-2.5">Requested By</th>
                      <th className="px-3 py-2.5">Traces</th>
                      <th className="px-3 py-2.5">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {orchRuns.map((r) => (
                      <tr
                        key={r.orchestration_run_id}
                        onClick={() => {
                          setSelected(r);
                          setSelectedTitle(`Orchestration ${r.orchestration_run_id}`);
                        }}
                        className="cursor-pointer transition-colors hover:bg-[#F5F1FA]/60"
                      >
                        <td className="px-3 py-2.5 font-mono text-[11px] font-medium text-[#5B2D90]">
                          {r.orchestration_run_id}
                        </td>
                        <td className="px-3 py-2.5 text-[#344054]">{r.mode}</td>
                        <td className="px-3 py-2.5">
                          <StatusBadge label={r.current_state} />
                        </td>
                        <td className="px-3 py-2.5 text-[#344054]">{r.requested_by}</td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#667085]">
                          {Object.keys(r.trace_ids).length} trace(s)
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">
                          {formatTimestamp(r.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-4 text-xs text-[#667085]">
                No orchestration runs recorded yet for this entity.
              </p>
            )}
          </Panel>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E4E7EC] bg-white px-4 py-3 text-xs text-[#475467] shadow-soft">
            <div className="flex items-center gap-2">
              <strong className="text-[#101828]">Optional AgentiQX Cloud Status:</strong>
              <StatusBadge label={health} />
            </div>
            <span className="text-[#667085]">
              Code-based FastAPI agents are the primary execution path.
            </span>
          </div>

          <Panel
            title="AgentiQX Execution History"
            subtitle="Click any row to inspect the execution payload"
          >
            {executions.length === 0 ? (
              <EmptyState message="No AgentiQX workflow executions found." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[660px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Execution ID</th>
                      <th className="px-3 py-2.5">Run ID</th>
                      <th className="px-3 py-2.5">Workflow</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">HTTP</th>
                      <th className="px-3 py-2.5">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {executions.map((e) => (
                      <tr
                        key={e.execution_id}
                        onClick={() => {
                          setSelected(e);
                          setSelectedTitle(`Execution Detail — ${e.execution_id}`);
                        }}
                        className="cursor-pointer transition-colors hover:bg-[#F5F1FA]/60"
                      >
                        <td className="px-3 py-2.5 font-mono text-[11px] font-medium text-[#5B2D90]">
                          {e.execution_id}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#344054]">
                          {e.run_id}
                        </td>
                        <td className="px-3 py-2.5 font-semibold uppercase text-[#101828]">
                          {e.workflow_key}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge label={e.status} />
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[#344054]">
                          {e.http_status_code ?? "—"}
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">
                          {formatTimestamp(e.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {selected ? (
            <Panel
              title={selectedTitle}
              action={
                <button onClick={() => setSelected(null)} className="mf-btn-secondary py-1">
                  Close
                </button>
              }
            >
              <div className="space-y-4">
                {(() => {
                  const stages = (selected as { stages?: Record<string, { agent_commentary?: { output?: string; trace_id?: string } }> })?.stages;
                  if (!stages) return null;
                  const entries = Object.entries(stages).filter(([, s]) => Boolean(s?.agent_commentary?.output));
                  if (entries.length === 0) return null;
                  return (
                    <div className="space-y-3">
                      {entries.map(([key, stage]) => (
                        <div key={key} className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-4">
                          <div className="mb-3 flex items-center justify-between gap-2 border-b border-[#E4E7EC] pb-2">
                            <span className="text-xs font-semibold uppercase tracking-wider text-[#5B2D90]">
                              {key} Agent Commentary
                            </span>
                            {stage.agent_commentary?.trace_id ? (
                              <span className="rounded bg-[#F2F4F7] px-1.5 py-0.5 font-mono text-[10px] text-[#344054]">
                                {stage.agent_commentary.trace_id}
                              </span>
                            ) : null}
                          </div>
                          <StructuredOutput content={stage.agent_commentary?.output || ""} />
                        </div>
                      ))}
                    </div>
                  );
                })()}
                <details className="group">
                  <summary className="cursor-pointer text-xs font-semibold text-[#667085] hover:text-[#101828]">
                    Raw JSON Payload
                  </summary>
                  <pre className="mf-code-block mt-2">{JSON.stringify(selected, null, 2)}</pre>
                </details>
              </div>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
