"use client";

import { useEffect, useState } from "react";
import { Loader2, Save } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { StructuredOutput } from "@/components/shared/StructuredOutput";
import { ErrorState, NoticeBanner, Panel, StatusBadge } from "@/components/shared/ui";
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
    <AppShell title="LLM Settings (Admin)" breadcrumb="MoneyFlow / Settings / LLM Provider">
      {!isAdmin ? (
        <ErrorState message="Administrator role required. Sign in at /login with role 'admin' to configure Ollama settings." />
      ) : (
        <div className="space-y-6">
          {error ? <ErrorState message={error} /> : null}
          {notice ? <NoticeBanner tone="success" message={notice} /> : null}

          <Panel
            title="Ollama & Cloudflare Tunnel Configuration"
            subtitle="All LLM calls are proxied through FastAPI. Credentials are never exposed to the browser."
          >
            <div className="space-y-6">
              <div>
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#667085]">
                  Endpoint &amp; Model
                </h3>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Ollama Base URL (localhost or *.trycloudflare.com)
                    </label>
                    <input
                      type="text"
                      value={baseUrl}
                      onChange={(e) => setBaseUrl(e.target.value)}
                      className="mf-input w-full text-sm"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Model Name
                    </label>
                    {models.length > 0 ? (
                      <select
                        value={modelName}
                        onChange={(e) => setModelName(e.target.value)}
                        className="mf-select w-full text-sm"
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
                        placeholder="e.g. llama3.2:3b"
                        value={modelName}
                        onChange={(e) => setModelName(e.target.value)}
                        className="mf-input w-full text-sm"
                      />
                    )}
                  </div>
                </div>
              </div>

              <div className="border-t border-[#EAECF0] pt-5">
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#667085]">
                  Inference Parameters
                </h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Temperature
                    </label>
                    <input
                      type="number"
                      step="0.05"
                      min="0"
                      max="2"
                      value={temperature}
                      onChange={(e) => setTemperature(Number(e.target.value))}
                      className="mf-input w-full text-sm tabular-nums"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Context Window
                    </label>
                    <input
                      type="number"
                      value={numCtx}
                      onChange={(e) => setNumCtx(Number(e.target.value))}
                      className="mf-input w-full text-sm tabular-nums"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Max Output Tokens
                    </label>
                    <input
                      type="number"
                      value={numPredict}
                      onChange={(e) => setNumPredict(Number(e.target.value))}
                      className="mf-input w-full text-sm tabular-nums"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      Timeout (seconds)
                    </label>
                    <input
                      type="number"
                      value={timeoutSec}
                      onChange={(e) => setTimeoutSec(Number(e.target.value))}
                      className="mf-input w-full text-sm tabular-nums"
                    />
                  </div>
                </div>
              </div>

              <div className="border-t border-[#EAECF0] pt-5">
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#667085]">
                  Cloudflare Access (Optional)
                </h3>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      CF-Access-Client-Id
                    </label>
                    <input
                      type="text"
                      value={cfClientId}
                      onChange={(e) => setCfClientId(e.target.value)}
                      className="mf-input w-full text-sm"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                      CF-Access-Client-Secret (encrypted at rest)
                    </label>
                    <input
                      type="password"
                      value={cfClientSecret}
                      onChange={(e) => setCfClientSecret(e.target.value)}
                      placeholder="Leave blank to keep existing"
                      className="mf-input w-full text-sm"
                    />
                  </div>
                </div>
              </div>

              <label className="flex items-center gap-2 text-xs font-medium text-[#344054]">
                <input
                  type="checkbox"
                  checked={toolCalling}
                  onChange={(e) => setToolCalling(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-[#D0D5DD] accent-[#5B2D90]"
                />
                Enable ChatOllama tool calling
              </label>

              <div className="flex flex-wrap gap-2 border-t border-[#EAECF0] pt-5">
                <button onClick={save} disabled={busy} className="mf-btn-primary">
                  {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                  Save Configuration
                </button>
                <button
                  onClick={() =>
                    runAction("test_connection", () =>
                      apiRequest("/settings/llm/test", { method: "POST" })
                    )
                  }
                  disabled={busy}
                  className="mf-btn-brand-outline"
                >
                  Test Connection
                </button>
                <button
                  onClick={() =>
                    runAction("discover_models", () => apiRequest("/settings/llm/models"))
                  }
                  disabled={busy}
                  className="mf-btn-secondary"
                >
                  Discover Models
                </button>
                <button
                  onClick={() =>
                    runAction("test_prompt", () =>
                      apiRequest(
                        "/settings/llm/test-prompt",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            prompt:
                              "Explain available liquidity vs projected closing balance in 2 sentences.",
                            expect_json: false,
                          }),
                        },
                        90000
                      )
                    )
                  }
                  disabled={busy}
                  className="mf-btn-secondary"
                >
                  Test Prompt
                </button>
                <button
                  onClick={() =>
                    runAction("test_json", () =>
                      apiRequest(
                        "/settings/llm/test-prompt",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            prompt:
                              'Return JSON: {"concept":"available_liquidity","explanation":"short"}',
                            expect_json: true,
                          }),
                        },
                        90000
                      )
                    )
                  }
                  disabled={busy}
                  className="mf-btn-secondary"
                >
                  Test JSON Output
                </button>
                <button
                  onClick={() =>
                    runAction("test_tool", () =>
                      apiRequest(
                        "/settings/llm/test-tool",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            projected_balance: "70000000",
                            minimum_buffer: "80000000",
                          }),
                        },
                        120000
                      )
                    )
                  }
                  disabled={busy}
                  className="inline-flex items-center justify-center rounded-lg border border-[#ABEFC6] bg-[#ECFDF3] px-3.5 py-2 text-xs font-semibold text-[#067647] transition-colors hover:bg-[#DCFAE6] disabled:opacity-50"
                >
                  Test Tool Calling
                </button>
              </div>
            </div>
          </Panel>

          {diag ? (
            <Panel
              title={`Diagnostic Result — ${String(diag.action)}`}
              action={
                <StatusBadge label={String(diag.status || (diag.reachable ? "ok" : "failed"))} />
              }
            >
              <div className="space-y-4">
                {typeof diag.response_text === "string" || typeof diag.final_response === "string" ? (
                  <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-4">
                    <StructuredOutput
                      content={String(diag.response_text || diag.final_response)}
                    />
                  </div>
                ) : null}
                <details open={typeof diag.response_text !== "string" && typeof diag.final_response !== "string"}>
                  <summary className="cursor-pointer text-xs font-semibold text-[#667085] hover:text-[#101828]">
                    Raw Diagnostic JSON
                  </summary>
                  <pre className="mf-code-block mt-2">{JSON.stringify(diag, null, 2)}</pre>
                </details>
              </div>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
