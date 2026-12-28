"use client";

import { useEffect, useState } from "react";
import { Bot, Check, CircleAlert, Cloud, Cpu, ExternalLink, KeyRound, Plug, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorState, Panel, StatusBadge } from "@/components/shared/ui";
import { apiRequest } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/AuthContext";

interface Config {
  base_url: string; model_name: string; temperature: number; num_ctx: number;
  num_predict: number; timeout_seconds: number; tool_calling_enabled: boolean;
  tunnel_token_configured: boolean; cf_access_client_id_configured: boolean;
  cf_access_client_secret_configured: boolean; persisted_in_database: boolean;
}

const agents = [
  ["WF1", "Liquidity Intelligence"], ["WF2", "Stress Intelligence"],
  ["WF3", "Funding Allocation"], ["WF4", "Treasury Coordination"],
];
const inputClass = "w-full rounded-xl border border-[#E8E6F2] bg-white px-3 py-2.5 text-sm text-[#2E334D] outline-none focus:border-[#844FC1]";
const primary = "rounded-xl bg-[#844FC1] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#6B3AA6] disabled:opacity-50";
const secondary = "rounded-xl border border-[#E8E6F2] bg-white px-4 py-2.5 text-xs font-semibold text-[#844FC1] disabled:opacity-50";

export default function LLMSettingsPage() {
  const { session } = useAuth();
  const isAdmin = session?.role === "admin";
  const [active, setActive] = useState<Config | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [modelName, setModelName] = useState("");
  const [token, setToken] = useState("");
  const [cfId, setCfId] = useState("");
  const [cfSecret, setCfSecret] = useState("");
  const [temperature, setTemperature] = useState(0.1);
  const [numCtx, setNumCtx] = useState(4096);
  const [numPredict, setNumPredict] = useState(512);
  const [timeout, setTimeoutSeconds] = useState(120);
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [diagnostic, setDiagnostic] = useState<Record<string, unknown> | null>(null);

  const sameHost = baseUrl.trim().replace(/\/$/, "") === (active?.base_url || "").replace(/\/$/, "");
  const configured = !!active?.model_name && active.tool_calling_enabled;
  function updateFromConfig(cfg: Config) {
    setActive(cfg); setBaseUrl(cfg.base_url); setModelName(cfg.model_name);
    setTemperature(cfg.temperature); setNumCtx(cfg.num_ctx);
    setNumPredict(cfg.num_predict); setTimeoutSeconds(cfg.timeout_seconds);
  }
  useEffect(() => {
    if (!isAdmin) return;
    apiRequest<Config>("/settings/llm").then(updateFromConfig)
      .catch(e => setError(e instanceof Error ? e.message : "Could not load settings"));
  }, [isAdmin]);

  function payload() {
    return {
      provider: "ollama", base_url: baseUrl.trim(), model_name: modelName,
      temperature, num_ctx: numCtx, num_predict: numPredict, timeout_seconds: timeout,
      tool_calling_enabled: true, tunnel_token: token || null,
      cf_access_client_id: cfId || null, cf_access_client_secret: cfSecret || null,
    };
  }

  async function discover() {
    setBusy("discover"); setError(""); setNotice(""); setDiagnostic(null);
    try {
      const res = await apiRequest<{ models: string[]; status: string }>("/settings/llm/discover", {
        method: "POST", body: JSON.stringify(payload()),
      }, 315000);
      setModels(res.models);
      if (!res.models.includes(modelName)) setModelName(res.models[0] || "");
      setNotice(res.models.length ? `Tunnel connected. Found ${res.models.length} installed model(s).` : "Connected, but no models are installed.");
    } catch (e) { setModels([]); setError(e instanceof Error ? e.message : "Connection failed"); }
    finally { setBusy(""); }
  }

  async function save() {
    setBusy("save"); setError(""); setNotice("");
    try {
      const res = await apiRequest<Config>("/settings/llm", {
        method: "PUT", body: JSON.stringify(payload()),
      }, 315000);
      updateFromConfig(res); setToken(""); setCfSecret(""); setCfId("");
      setNotice(`${res.model_name} is now the shared Ollama model for all four MoneyFlow agents.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Activation failed"); }
    finally { setBusy(""); }
  }

  async function test(kind: "connection" | "prompt" | "tool") {
    setBusy(kind); setError(""); setNotice(""); setDiagnostic(null);
    const endpoint = kind === "connection" ? "/settings/llm/test" : kind === "prompt" ? "/settings/llm/test-prompt" : "/settings/llm/test-tool";
    const body = kind === "prompt" ? {prompt: "Explain available liquidity versus projected closing balance in two sentences.", expect_json: false}
      : kind === "tool" ? {projected_balance: "70000000", minimum_buffer: "80000000"} : undefined;
    try {
      const res = await apiRequest<Record<string, unknown>>(endpoint, {method: "POST", ...(body ? {body: JSON.stringify(body)} : {})}, 615000);
      setDiagnostic({ test: kind, ...res });
    } catch (e) { setError(e instanceof Error ? e.message : "Test failed"); }
    finally { setBusy(""); }
  }

  return (
    <AppShell title="AI Model Settings" breadcrumb="MoneyFlow / Settings / AI Model">
      {!isAdmin ? <ErrorState message="An authorized administrator account is required to manage the shared Ollama model." /> :
      <div className="space-y-5">
        <div className="rounded-2xl border border-[#E8E6F2] bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-[#F3ECFA] p-3 text-[#844FC1]"><Cpu className="h-6 w-6" /></div>
              <div><p className="text-xs font-medium text-[#6C7293]">Shared inference provider</p>
              <p className="text-xl font-extrabold text-[#2E334D]">{active?.model_name || "No model selected"}</p>
              <p className="mt-1 text-xs text-[#6C7293]">Local Ollama · {configured ? "Configuration active" : "Awaiting configuration"}</p></div>
            </div>
            <StatusBadge label={configured ? "configured" : "not configured"} />
          </div>
          <div className="mt-5 grid grid-cols-2 gap-2 lg:grid-cols-4">
            {agents.map(([wf, label]) => <div key={wf} className="rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] p-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#844FC1]"><Bot className="h-4 w-4" />{wf}</div>
              <div className="mt-1 text-sm font-semibold text-[#2E334D]">{label}</div>
              <p className="mt-1 text-[11px] text-[#6C7293]">{configured ? "Shared model assigned" : "Awaiting model"}</p>
            </div>)}
          </div>
        </div>
        {error && <ErrorState message={error} />}
        {notice && <div className="flex gap-2 rounded-xl border border-[#C4E4D5] bg-[#EEF8F3] p-3 text-xs text-[#16704B]"><Check className="h-4 w-4 shrink-0" />{notice}</div>}

        <Panel title="Connect your Ollama server" subtitle="Run Ollama on your computer, then connect securely through a Cloudflare Tunnel.">
          <div className="grid gap-3 rounded-xl bg-[#F8F9FA] p-4 text-xs text-[#2E334D] md:grid-cols-3">
            <div><div className="flex items-center gap-2 font-bold"><Cpu className="h-4 w-4 text-[#844FC1]" />Start Ollama</div><code className="mt-2 block break-all text-[11px]">ollama serve</code></div>
            <div><div className="flex items-center gap-2 font-bold"><ShieldCheck className="h-4 w-4 text-[#844FC1]" />Start the protected proxy</div><code className="mt-2 block break-all text-[11px]">python scripts/ollama_tunnel_proxy.py</code></div>
            <div><div className="flex items-center gap-2 font-bold"><Cloud className="h-4 w-4 text-[#844FC1]" />Open the tunnel</div><code className="mt-2 block break-all text-[11px]">cloudflared tunnel --url http://127.0.0.1:11435</code></div>
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <label className="text-xs font-semibold text-[#6C7293]">Cloudflare Tunnel HTTPS URL
              <input className={inputClass + " mt-1"} placeholder="https://your-tunnel.trycloudflare.com" value={baseUrl} onChange={e => {setBaseUrl(e.target.value); setModels([]); setModelName("");}} />
            </label>
            <label className="text-xs font-semibold text-[#6C7293]">Local proxy access token
              <input className={inputClass + " mt-1"} type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} placeholder={sameHost && active?.tunnel_token_configured ? "Saved — leave blank to keep" : "Paste the token shown by the proxy"} />
            </label>
          </div>
          <details className="mt-3 text-xs text-[#6C7293]"><summary className="cursor-pointer font-semibold">Advanced: Cloudflare Access service credentials (named tunnels)</summary>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <input className={inputClass} value={cfId} onChange={e => setCfId(e.target.value)} placeholder={sameHost && active?.cf_access_client_id_configured ? "Client ID saved" : "CF-Access-Client-Id"} />
              <input className={inputClass} type="password" value={cfSecret} onChange={e => setCfSecret(e.target.value)} placeholder={sameHost && active?.cf_access_client_secret_configured ? "Client secret saved" : "CF-Access-Client-Secret"} />
            </div>
          </details>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button className={primary} disabled={!!busy || !baseUrl.trim()} onClick={discover}>{busy === "discover" ? "Connecting…" : "Connect & discover models"}</button>
            <span className="text-[11px] text-[#6C7293]">The URL and credentials are verified by the backend, not your browser.</span>
          </div>
          <div className="mt-3 flex gap-2 text-[11px] text-[#876314]"><CircleAlert className="h-4 w-4 shrink-0" />Keep your PC, Ollama, proxy and cloudflared running. A Quick Tunnel URL changes when it restarts.</div>
        </Panel>

        <Panel title="Model and inference parameters" subtitle="Select one installed model. All four agents and the orchestrator share this configuration.">
          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-xs font-semibold text-[#6C7293]">Model
              <select className={inputClass + " mt-1"} value={modelName} onChange={e => setModelName(e.target.value)}>
                <option value="">Discover installed models first</option>
                {Array.from(new Set([...(modelName ? [modelName] : []), ...models])).map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            {[
              ["Temperature",temperature,setTemperature,0,2,0.05],
              ["Context window",numCtx,setNumCtx,512,131072,512],
              ["Max output tokens",numPredict,setNumPredict,16,8192,16],
              ["Agent timeout (seconds)",timeout,setTimeoutSeconds,10,300,10],
            ].map(([label,value,setter,min,max,step]) => <label key={String(label)} className="text-xs font-semibold text-[#6C7293]">{String(label)}
              <input className={inputClass + " mt-1"} type="number" min={Number(min)} max={Number(max)} step={Number(step)} value={Number(value)} onChange={e => (setter as (n:number)=>void)(Number(e.target.value))} />
            </label>)}
          </div>
          <div className="mt-4 flex items-center gap-2 text-xs text-[#6C7293]"><KeyRound className="h-4 w-4 text-[#844FC1]" />Tool calling enabled for authoritative financial calculations. Secrets are encrypted server-side.</div>
          <button className={primary + " mt-4"} disabled={!!busy || !modelName} onClick={save}>{busy === "save" ? "Verifying & saving…" : "Activate model for all agents"}</button>
        </Panel>

        <Panel title="Verify active connection" subtitle="Check reachability, prompt generation and the model's ability to call a deterministic treasury tool.">
          <div className="flex flex-wrap gap-2">
            <button className={secondary} disabled={!!busy || !configured} onClick={() => test("connection")}><Plug className="mr-1 inline h-4 w-4" />{busy === "connection" ? "Testing…" : "Test connection"}</button>
            <button className={secondary} disabled={!!busy || !configured} onClick={() => test("prompt")}>{busy === "prompt" ? "Generating…" : "Test prompt"}</button>
            <button className={secondary} disabled={!!busy || !configured} onClick={() => test("tool")}>{busy === "tool" ? "Running tool…" : "Test tool calling"}</button>
          </div>
          {diagnostic && <div className="mt-4 rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] p-4">
            <div className="flex items-center justify-between"><p className="text-xs font-bold text-[#2E334D]">Test result: {String(diagnostic.test)}</p><StatusBadge label={String(diagnostic.status || (diagnostic.reachable ? "connected" : "failed"))} /></div>
            <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap break-words text-xs text-[#2E334D]">{JSON.stringify(diagnostic, null, 2)}</pre>
          </div>}
          <a href="/workflows" className="mt-4 inline-flex items-center gap-1 text-xs font-bold text-[#844FC1]">Open workflow orchestrator <ExternalLink className="h-3.5 w-3.5" /></a>
        </Panel>
      </div>}
    </AppShell>
  );
}
