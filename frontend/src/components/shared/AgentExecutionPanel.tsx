"use client";

import { useState } from "react";
import { Bot } from "lucide-react";
import { ErrorState, Panel, StatusBadge } from "@/components/shared/ui";
import { apiRequest } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/AuthContext";

interface AgentRunResult {
  trace_id: string;
  agent_id: string;
  run_id: string | null;
  status: string;
  final_output: string | null;
  tool_calls_count: number;
  iterations: number;
  error_code: string | null;
  error_message: string | null;
}

export function AgentExecutionPanel({
  title,
  endpoint,
  defaultPrompt,
  extraBody = {},
}: {
  title: string;
  endpoint: string;
  defaultPrompt: string;
  extraBody?: Record<string, unknown>;
}) {
  const { session, selectedEntityId } = useAuth();
  const [prompt, setPrompt] = useState(defaultPrompt);
  const [result, setResult] = useState<AgentRunResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await apiRequest<AgentRunResult>(
        endpoint,
        {
          method: "POST",
          body: JSON.stringify({
            prompt,
            entity_id: selectedEntityId,
            ...extraBody,
          }),
        },
        315000
      );
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent execution failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title={title}
      subtitle="Code-based FastAPI agent via configured Ollama provider · Synthetic data environment"
      action={
        <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
          <Bot className="h-3.5 w-3.5" />
          Traceable Tool Calling
        </span>
      }
    >
      {!session ? (
        <p className="text-xs text-[#64748B]">
          Sign in at <a href="/login" className="font-bold text-[#844FC1] underline">/login</a> to invoke this agent.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              className="flex-1 rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] px-3.5 py-2.5 text-xs font-medium text-[#2E334D] transition-all duration-200 focus:border-[#844FC1] focus:bg-white focus:outline-none"
            />
            <button
              onClick={run}
              disabled={busy || !prompt.trim()}
              className="rounded-xl bg-[#844FC1] px-4 py-2.5 text-xs font-bold text-white shadow-pill transition-all duration-200 hover:scale-[1.02] hover:bg-[#6B3AA6] active:scale-[0.98] disabled:opacity-60"
            >
              {busy ? "Running Agent…" : "Ask Agent"}
            </button>
          </div>
          {error ? <ErrorState message={error} /> : null}
          {result ? (
            <div className="rounded-2xl border border-[#E8E6F2] bg-[#F8F9FA] p-4 text-xs animate-mf-pop">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] text-[#6C7293]">
                  Trace: {result.trace_id} · Tools: {result.tool_calls_count} · Iters: {result.iterations}
                </span>
                <StatusBadge label={result.status} />
              </div>
              <p className="whitespace-pre-wrap text-[#1E293B]">
                {result.final_output || result.error_message || "No output returned."}
              </p>
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}
