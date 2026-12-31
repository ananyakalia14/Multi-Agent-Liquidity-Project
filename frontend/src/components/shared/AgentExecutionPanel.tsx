"use client";

import { useState } from "react";
import { Bot, Loader2, Send } from "lucide-react";
import { StructuredOutput } from "@/components/shared/StructuredOutput";
import { ErrorState, Panel, StatusBadge } from "@/components/shared/ui";
import { apiRequest } from "@/lib/api/client";
import { useLlmProviderLabel } from "@/lib/api/useLlmProviderLabel";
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
  const providerInfo = useLlmProviderLabel();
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
        120000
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
      subtitle={providerInfo.subtitle}
      action={
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[#DFD3EE] bg-[#F5F1FA] px-2 py-0.5 text-[11px] font-medium text-[#5B2D90]">
          <Bot className="h-3.5 w-3.5" />
          Tool-Calling Agent
        </span>
      }
    >
      {!session ? (
        <p className="text-xs text-[#667085]">
          Sign in at{" "}
          <a href="/login" className="font-semibold text-[#5B2D90] underline">
            /login
          </a>{" "}
          to invoke this agent.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !busy && prompt.trim()) run();
              }}
              placeholder="Ask the treasury agent…"
              className="mf-input flex-1"
            />
            <button
              onClick={run}
              disabled={busy || !prompt.trim()}
              className="mf-btn-primary shrink-0 px-4"
            >
              {busy ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Running…
                </>
              ) : (
                <>
                  <Send className="h-3.5 w-3.5" />
                  Ask Agent
                </>
              )}
            </button>
          </div>

          {error ? <ErrorState message={error} /> : null}

          {result ? (
            <div className="overflow-hidden rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] animate-mf-pop">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E4E7EC] bg-white px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#667085]">
                  <span className="rounded bg-[#F2F4F7] px-1.5 py-0.5 text-[#344054]">
                    {result.trace_id}
                  </span>
                  <span>Tools: {result.tool_calls_count}</span>
                  <span>·</span>
                  <span>Iterations: {result.iterations}</span>
                </div>
                <StatusBadge label={result.status} />
              </div>
              <div className="p-4">
                <StructuredOutput
                  content={result.final_output || result.error_message || "No output returned."}
                />
              </div>
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}
