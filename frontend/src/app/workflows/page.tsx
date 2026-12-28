"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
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
import { apiRequest } from "@/lib/api/client";
import { formatTimestamp } from "@/lib/formatting";
import type { WorkflowExecution } from "@/types";

const WF_LABELS: Record<string, string> = {
  wf1: "WF1 — Liquidity Position",
  wf2: "WF2 — Stress Intelligence",
  wf3: "WF3 — Funding Allocation",
  wf4: "WF4 — Treasury Action Simulation",
};

export default function WorkflowsPage() {
  const { session, selectedEntityId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [orchRuns, setOrchRuns] = useState<OrchestrationRunDTO[]>([]);
  const [health, setHealth] = useState<string>("unknown");
  const [selected, setSelected] = useState<unknown | null>(null);
  const [selectedTitle, setSelectedTitle] = useState<string>("");
  const [mode, setMode] = useState<"analyse_only" | "funding_analysis" | "prepare_approval">("funding_analysis");
  const [includeLLM, setIncludeLLM] = useState(false);
  const [activeModel, setActiveModel] = useState('');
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

  useEffect(() => {
    if (!session) return;
    apiRequest<{configured: boolean; model_name: string; tool_calling_enabled: boolean}>("/settings/llm/status")
      .then((s) => {
        setActiveModel(s.configured && s.tool_calling_enabled ? s.model_name : "");
        setIncludeLLM(s.configured && s.tool_calling_enabled);
      })
      .catch(() => setActiveModel(""));
  }, [session]);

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

  return (
    <AppShell title="Workflow Monitoring" breadcrumb="MoneyFlow / Workflow Monitoring">
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}

          <Panel
            title="Central Multi-Agent Orchestrator (WF1 → WF2 → WF3 → WF4)"
            subtitle="Deterministic state machine executing Python engines with optional Ollama agent commentary"
          >
            {!session ? (
              <p className="text-xs text-[#6C7293]">
                Sign in at <a href="/login" className="font-medium text-[#844FC1] underline">/login</a> to launch an orchestration run.
              </p>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as typeof mode)}
                  className="rounded border border-[#E8E6F2] bg-white px-3 py-1.5 text-xs"
                >
                  <option value="analyse_only">analyse_only (WF1 + WF2)</option>
                  <option value="funding_analysis">funding_analysis (WF1 + WF2 + WF3)</option>
                  <option value="prepare_approval">prepare_approval (WF1–WF4 pending)</option>
                </select>
                <label className="flex items-center gap-1.5 text-xs text-[#2E334D]">
                  <input
                    type="checkbox"
                    checked={includeLLM}
                    onChange={(e) => setIncludeLLM(e.target.checked)}
                  />
                  {activeModel ? `Include ${activeModel} agent commentary` : 'Include Ollama agent commentary (configure in LLM Settings)'}
                </label>
                <button
                  onClick={handleStartOrch}
                  disabled={running}
                  className="rounded bg-[#844FC1] px-4 py-1.5 text-xs font-medium text-white hover:bg-[#6B3AA6] disabled:opacity-60"
                >
                  {running ? "Running Orchestration…" : "Start Orchestration"}
                </button>
              </div>
            )}

            {orchRuns.length > 0 ? (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E8E6F2] text-[#6C7293]">
                      <th className="pb-2 font-medium">Run ID</th>
                      <th className="pb-2 font-medium">Mode</th>
                      <th className="pb-2 font-medium">State</th>
                      <th className="pb-2 font-medium">Requested By</th>
                      <th className="pb-2 font-medium">Traces</th>
                      <th className="pb-2 font-medium">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E8E6F2]">
                    {orchRuns.map((r) => (
                      <tr
                        key={r.orchestration_run_id}
                        onClick={() => {
                          setSelected(r);
                          setSelectedTitle(`Orchestration ${r.orchestration_run_id}`);
                        }}
                        className="cursor-pointer hover:bg-slate-50"
                      >
                        <td className="py-2 font-mono text-[11px]">{r.orchestration_run_id}</td>
                        <td className="py-2">{r.mode}</td>
                        <td className="py-2">
                          <StatusBadge label={r.current_state} />
                        </td>
                        <td className="py-2">{r.requested_by}</td>
                        <td className="py-2 font-mono text-[10px]">
                          {Object.keys(r.trace_ids).length} trace(s)
                        </td>
                        <td className="py-2 text-[#6C7293]">{formatTimestamp(r.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-3 text-xs text-[#6C7293]">No orchestration runs recorded yet for this entity.</p>
            )}
          </Panel>

          <div className="rounded-md border border-[#E8E6F2] bg-white px-4 py-2.5 text-xs text-[#6C7293]">
            <strong>Optional AgentiQX Cloud Status:</strong> <StatusBadge label={health} />{" "}
            <span className="ml-2">
              Local FastAPI code-based agents are the primary execution path; AgentiQX remains optional.
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            {(["wf1", "wf2", "wf3", "wf4"] as const).map((key) => {
              const wfExecs = executions.filter((e) => e.workflow_key === key);
              const passed = wfExecs.filter((e) => e.status === "completed").length;
              const failed = wfExecs.length - passed;
              const latest = wfExecs[0];
              return (
                <div key={key} className="rounded-md border border-[#E8E6F2] bg-white p-4 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold text-[#2E334D]">{WF_LABELS[key]}</h3>
                    <StatusBadge label={latest?.status || "untested"} />
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <dt className="text-[#6C7293]">Cloud Runs</dt>
                      <dd className="font-semibold tabular-nums">{wfExecs.length}</dd>
                    </div>
                    <div>
                      <dt className="text-[#6C7293]">Passed / Failed</dt>
                      <dd className="font-semibold tabular-nums">
                        {passed} / {failed}
                      </dd>
                    </div>
                  </dl>
                  <p className="mt-2 text-[11px] text-[#6C7293]">
                    Last: {latest ? formatTimestamp(latest.created_at) : "Never executed"}
                  </p>
                </div>
              );
            })}
          </div>

          <Panel title="AgentiQX Execution History" subtitle="Click any execution row to inspect JSON details">
            {executions.length === 0 ? (
              <EmptyState message="No AgentiQX workflow executions found." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E8E6F2] text-[#6C7293]">
                      <th className="pb-2 font-medium">Execution ID</th>
                      <th className="pb-2 font-medium">Run ID</th>
                      <th className="pb-2 font-medium">Workflow</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">HTTP</th>
                      <th className="pb-2 font-medium">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E8E6F2]">
                    {executions.map((e) => (
                      <tr
                        key={e.execution_id}
                        onClick={() => {
                          setSelected(e);
                          setSelectedTitle(`Execution Detail — ${e.execution_id}`);
                        }}
                        className="cursor-pointer hover:bg-slate-50"
                      >
                        <td className="py-2 font-mono text-[11px]">{e.execution_id}</td>
                        <td className="py-2 font-mono text-[11px]">{e.run_id}</td>
                        <td className="py-2 uppercase font-medium">{e.workflow_key}</td>
                        <td className="py-2">
                          <StatusBadge label={e.status} />
                        </td>
                        <td className="py-2 font-mono">{e.http_status_code ?? "—"}</td>
                        <td className="py-2 text-[#6C7293]">{formatTimestamp(e.created_at)}</td>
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
                <button
                  onClick={() => setSelected(null)}
                  className="rounded border border-[#E8E6F2] px-2.5 py-1 text-xs"
                >
                  Close
                </button>
              }
            >
              <pre className="max-h-96 overflow-auto rounded bg-[#6B3AA6] p-4 text-xs text-slate-100">
                {JSON.stringify(selected, null, 2)}
              </pre>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
