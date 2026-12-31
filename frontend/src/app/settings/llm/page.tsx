"use client";
import { useEffect, useState } from "react";
import { Cpu, CheckCircle2, Loader2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { StructuredOutput } from "@/components/shared/StructuredOutput";
import { Panel, ErrorState } from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import { apiRequest } from "@/lib/api/client";

type Config = { provider: string; model_name: string; configured: boolean; tool_calling_enabled: boolean };
export default function ModelSettingsPage() {
  const { session } = useAuth();
  const [config, setConfig] = useState<Config|null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [result, setResult] = useState<Record<string, unknown>|null>(null);
  useEffect(() => { if (session) apiRequest<Config>("/settings/llm/status").then(setConfig).catch(e=>setError(e.message)); }, [session]);
  async function test(path:string, body:object={}) {
    setBusy(path);setError("");setResult(null);
    try { setResult(await apiRequest<Record<string,unknown>>(path,{method:"POST",body:JSON.stringify(body)},130000)); }
    catch(e){setError(e instanceof Error ? e.message : "Test failed");}
    finally{setBusy("");}
  }
  const hasModelText =
    typeof result?.response_text === "string" || typeof result?.final_response === "string";
  return <AppShell title="AI Model Settings" breadcrumb="MoneyFlow / Settings / AI Model"><div className="space-y-5">
    <Panel title="AI Model Settings" subtitle="Shared hosted Groq inference for WF1–WF4">
      <div className="flex items-center gap-4 py-4"><Cpu className="h-9 w-9 text-[#5B2D90]"/><div>
        <p className="text-xs text-[#667085]">Groq Cloud</p><h2 className="text-xl font-semibold">{config?.model_name || "Loading model…"}</h2>
        <p className="text-xs text-[#667085]">{config?.configured ? "Server credentials configured" : "Not configured"}</p></div>
        {config?.configured && <CheckCircle2 className="h-6 w-6 text-green-600"/>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{["Liquidity Intelligence","Stress Intelligence","Funding Allocation","Treasury Coordination"].map((name,i)=><div key={name} className="rounded-lg border border-[#E4E7EC] p-3"><p className="text-xs text-[#5B2D90]">WF{i+1}</p><p className="font-medium text-sm">{name}</p></div>)}</div>
    </Panel>
    {error && <ErrorState message={error}/>}
    {session?.role==="admin" && <Panel title="Diagnostics" subtitle="Credentials are stored on Render, never in the browser.">
      <div className="flex flex-wrap gap-2">{[["/settings/llm/test","Connection",{}],["/settings/llm/test-prompt","Prompt",{prompt:"Reply with a short confirmation that inference is working."}],["/settings/llm/test-tool","Tool calling",{}]].map(([path,label,body])=><button key={String(path)} className="mf-btn-primary" disabled={!!busy} onClick={()=>test(String(path),body as object)}>{busy===path && <Loader2 className="h-4 w-4 animate-spin"/>}{String(label)}</button>)}</div>
      {result && (
        <div className="mt-4 space-y-3">
          {hasModelText ? (
            <div className="rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-4">
              <StructuredOutput
                content={String(result.response_text || result.final_response)}
              />
            </div>
          ) : null}
          <details open={!hasModelText}>
            <summary className="cursor-pointer text-xs font-semibold text-[#667085] hover:text-[#101828]">
              Raw Diagnostic JSON
            </summary>
            <pre className="mf-code-block mt-2">{JSON.stringify(result, null, 2)}</pre>
          </details>
        </div>
      )}
    </Panel>}
  </div></AppShell>;
}
