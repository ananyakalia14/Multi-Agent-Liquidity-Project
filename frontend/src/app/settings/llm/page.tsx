"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorState, Panel, StatusBadge } from "@/components/shared/ui";
import { apiRequest } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/AuthContext";

interface PublicLLMConfig {
  provider: string;
  base_url: string;
  model_name: string;
  temperature: number;
  num_ctx: number;
  num_predict: number;
  timeout_seconds: number;
  tool_calling_enabled: boolean;
  cf_access_client_id_configured: boolean;
  cf_access_client_secret_configured: boolean;
}

export default function LLMSettingsPage() {
  const { session } = useAuth();
  const isAdmin = session?.role === "admin";

  const [baseUrl, setBaseUrl] = useState("http://localhost:11434");
  const [modelName, setModelName] = useState("");
  const [temperature, setTemperature] = useState(0.1);
  const [numCtx, setNumCtx] = useState(8192);
  const [numPredict, setNumPredict] = useState(512);
  const [timeoutSec, setTimeoutSec] = useState(60);
  const [toolCalling, setToolCalling] = useState(true);
  const [cfClientId, setCfClientId] = useState("");
  const [cfClientSecret, setCfClientSecret] = useState("");

  const [models, setModels] = useState<string[]>([]);
  const [diag, setDiag] = useState<Record<string, unknown> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!isAdmin) return;
    apiRequest<PublicLLMConfig>("/settings/llm")
      .then((cfg) => {
        setBaseUrl(cfg.base_url);
        setModelName(cfg.model_name);
        setTemperature(cfg.temperature);
        setNumCtx(cfg.num_ctx);
        setNumPredict(cfg.num_predict);
        setTimeoutSec(cfg.timeout_seconds);
        setToolCalling(cfg.tool_calling_enabled);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load LLM settings"));
  }, [isAdmin]);

  async function save() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest<PublicLLMConfig>("/settings/llm", {
        method: "PUT",
        body: JSON.stringify({
          provider: "ollama",
          base_url: baseUrl,
          model_name: modelName,
          temperature,
          num_ctx: numCtx,
          num_predict: numPredict,
          timeout_seconds: timeoutSec,
          tool_calling_enabled: toolCalling,
          cf_access_client_id: cfClientId,
          cf_access_client_secret: cfClientSecret || null,
        }),
      });
      setCfClientSecret("");
      setNotice("LLM configuration saved securely on FastAPI backend (credentials encrypted at rest).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  async function runAction(label: string, fn: () => Promise<Record<string, unknown>>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await fn();
      setDiag({ action: label, ...res });
      if (Array.isArray(res.models)) {
        setModels(res.models as string[]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : `${label} failed`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell title="LLM Settings (Admin)" breadcrumb="LiquidityOS / Settings / LLM">
      {!isAdmin ? (
        <ErrorState message="Administrator role required. Sign in at /login with role 'admin' to configure Ollama settings." />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}
          {notice ? (
            <div className="rounded border border-[#C4E4D5] bg-[#EEF8F3] px-4 py-2.5 text-xs text-[#16845B]">
              {notice}
            </div>
          ) : null}

          <Panel
            title="Ollama / Cloudflare Tunnel Configuration"
            subtitle="All LLM calls are proxied through FastAPI. Never exposed to browser env vars."
          >
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Ollama Base URL (localhost or *.trycloudflare.com)
                </label>
                <input
                  type="text"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Model Name</label>
                {models.length > 0 ? (
                  <select
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    className="w-full rounded border border-[#E3E8EF] bg-white px-3 py-2 text-sm"
                  >
                    <option value="">Select discovered model…</option>
                    {models.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    placeholder="e.g. llama3.2"
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                  />
                )}
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Temperature</label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="2"
                  value={temperature}
                  onChange={(e) => setTemperature(Number(e.target.value))}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Context Window (num_ctx)</label>
                <input
                  type="number"
                  value={numCtx}
                  onChange={(e) => setNumCtx(Number(e.target.value))}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Max Output Tokens</label>
                <input
                  type="number"
                  value={numPredict}
                  onChange={(e) => setNumPredict(Number(e.target.value))}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Timeout (seconds)</label>
                <input
                  type="number"
                  value={timeoutSec}
                  onChange={(e) => setTimeoutSec(Number(e.target.value))}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Optional CF-Access-Client-Id
                </label>
                <input
                  type="text"
                  value={cfClientId}
                  onChange={(e) => setCfClientId(e.target.value)}
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Optional CF-Access-Client-Secret (encrypted at rest)
                </label>
                <input
                  type="password"
                  value={cfClientSecret}
                  onChange={(e) => setCfClientSecret(e.target.value)}
                  placeholder="Leave blank to keep existing"
                  className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm"
                />
              </div>
            </div>

            <label className="mt-4 flex items-center gap-2 text-xs text-[#1E293B]">
              <input
                type="checkbox"
                checked={toolCalling}
                onChange={(e) => setToolCalling(e.target.checked)}
              />
              Enable ChatOllama tool calling
            </label>

            <div className="mt-5 flex flex-wrap gap-2">
              <button
                onClick={save}
                disabled={busy}
                className="rounded bg-[#14243A] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#1E3350] disabled:opacity-60"
              >
                Save Configuration
              </button>
              <button
                onClick={() => runAction("test_connection", () => apiRequest("/settings/llm/test", { method: "POST" }))}
                disabled={busy}
                className="rounded border border-[#14243A] px-3.5 py-2 text-xs font-medium text-[#14243A]"
              >
                Test Connection
              </button>
              <button
                onClick={() => runAction("discover_models", () => apiRequest("/settings/llm/models"))}
                disabled={busy}
                className="rounded border border-[#14243A] px-3.5 py-2 text-xs font-medium text-[#14243A]"
              >
                Discover Models
              </button>
              <button
                onClick={() =>
                  runAction("test_prompt", () =>
                    apiRequest("/settings/llm/test-prompt", {
                      method: "POST",
                      body: JSON.stringify({
                        prompt: "Explain available liquidity vs projected closing balance in 2 sentences.",
                        expect_json: false,
                      }),
                    }, 90000)
                  )
                }
                disabled={busy}
                className="rounded border border-[#14243A] px-3.5 py-2 text-xs font-medium text-[#14243A]"
              >
                Test Prompt
              </button>
              <button
                onClick={() =>
                  runAction("test_json", () =>
                    apiRequest("/settings/llm/test-prompt", {
                      method: "POST",
                      body: JSON.stringify({
                        prompt: 'Return JSON: {"concept":"available_liquidity","explanation":"short"}',
                        expect_json: true,
                      }),
                    }, 90000)
                  )
                }
                disabled={busy}
                className="rounded border border-[#14243A] px-3.5 py-2 text-xs font-medium text-[#14243A]"
              >
                Test JSON Output
              </button>
              <button
                onClick={() =>
                  runAction("test_tool", () =>
                    apiRequest("/settings/llm/test-tool", {
                      method: "POST",
                      body: JSON.stringify({
                        projected_balance: "70000000",
                        minimum_buffer: "80000000",
                      }),
                    }, 120000)
                  )
                }
                disabled={busy}
                className="rounded border border-[#16845B] px-3.5 py-2 text-xs font-medium text-[#16845B]"
              >
                Test Tool Calling
              </button>
            </div>
          </Panel>

          {diag ? (
            <Panel
              title={`Diagnostic Result — ${String(diag.action)}`}
              action={<StatusBadge label={String(diag.status || (diag.reachable ? "ok" : "failed"))} />}
            >
              <pre className="max-h-96 overflow-auto rounded bg-[#0D1929] p-4 text-xs text-slate-100">
                {JSON.stringify(diag, null, 2)}
              </pre>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
