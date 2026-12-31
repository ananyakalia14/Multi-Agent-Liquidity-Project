"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api/client";

export interface ProviderLabelInfo {
  provider: string | null;
  modelName: string | null;
  displayLabel: string;
  commentaryLabel: string;
  subtitle: string;
  loaded: boolean;
}

const FALLBACK: ProviderLabelInfo = {
  provider: null,
  modelName: null,
  displayLabel: "Configured AI Provider",
  commentaryLabel: "Optional LLM Commentary",
  subtitle: "Traceable FastAPI agent backed by the configured AI provider",
  loaded: false,
};

let cached: ProviderLabelInfo | null = null;
let inflight: Promise<ProviderLabelInfo> | null = null;

function formatProviderName(raw: string): string {
  const lower = raw.toLowerCase();
  if (lower === "groq") return "Groq Cloud";
  if (lower === "ollama") return "Ollama";
  return raw;
}

async function fetchProviderOnce(): Promise<ProviderLabelInfo> {
  if (cached) return cached;
  if (inflight) return inflight;

  inflight = (async () => {
    try {
      // Non-inference metadata call only (no prompt / no model discovery)
      let data: Record<string, unknown> | null = null;
      try {
        data = await apiRequest<Record<string, unknown>>("/settings/llm/status", {}, 5000);
      } catch {
        data = await apiRequest<Record<string, unknown>>("/settings/llm/health", {}, 5000);
      }
      const provider = typeof data?.provider === "string" && data.provider.trim() ? data.provider.trim() : null;
      const modelName = typeof data?.model_name === "string" && data.model_name.trim() ? data.model_name.trim() : null;
      if (!provider) {
        cached = { ...FALLBACK, loaded: true };
        return cached;
      }
      const pretty = formatProviderName(provider);
      const displayLabel = modelName ? `${pretty} (${modelName})` : pretty;
      cached = {
        provider,
        modelName,
        displayLabel,
        commentaryLabel: `Include ${pretty} agent commentary`,
        subtitle: `Traceable FastAPI agent backed by ${displayLabel}`,
        loaded: true,
      };
      return cached;
    } catch {
      cached = { ...FALLBACK, loaded: true };
      return cached;
    } finally {
      inflight = null;
    }
  })();

  return inflight;
}

/**
 * Lightweight, zero-inference hook that reads the actual configured provider/model
 * once per browser session and falls back cleanly to neutral wording.
 */
export function useLlmProviderLabel(): ProviderLabelInfo {
  const [info, setInfo] = useState<ProviderLabelInfo>(cached ?? FALLBACK);

  useEffect(() => {
    if (cached) {
      setInfo(cached);
      return;
    }
    let mounted = true;
    fetchProviderOnce().then((res) => {
      if (mounted) setInfo(res);
    });
    return () => {
      mounted = false;
    };
  }, []);

  return info;
}
