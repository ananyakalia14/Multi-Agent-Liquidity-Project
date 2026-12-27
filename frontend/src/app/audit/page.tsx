"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
} from "@/components/shared/ui";
import { fetchAuditLogs } from "@/lib/api";
import { formatTimestamp } from "@/lib/formatting";
import type { AuditLog } from "@/types";

export default function AuditPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<AuditLog | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchAuditLogs(200)
      .then(setLogs)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load audit logs"))
      .finally(() => setLoading(false));
  }, []);

  const filtered = logs.filter((l) => {
    if (!query.trim()) return true;
    const q = query.toLowerCase();
    return (
      l.audit_id.toLowerCase().includes(q) ||
      l.event_type.toLowerCase().includes(q) ||
      l.actor.toLowerCase().includes(q) ||
      (l.run_id || "").toLowerCase().includes(q) ||
      (l.workflow_id || "").toLowerCase().includes(q)
    );
  });

  return (
    <AppShell title="Audit & Governance" breadcrumb="LiquidityOS / Audit & Governance">
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : (
        <div className="space-y-6">
          <Panel
            title="Immutable Audit Trail (Read-Only)"
            subtitle={`Showing ${filtered.length} of ${logs.length} audit records`}
            action={
              <input
                type="text"
                placeholder="Filter by run ID, actor, event…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="w-64 rounded border border-[#E3E8EF] px-2.5 py-1 text-xs"
              />
            }
          >
            {filtered.length === 0 ? (
              <EmptyState message="No audit records match your filter." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Audit ID</th>
                      <th className="pb-2 font-medium">Event Type</th>
                      <th className="pb-2 font-medium">Run ID</th>
                      <th className="pb-2 font-medium">Workflow</th>
                      <th className="pb-2 font-medium">Actor</th>
                      <th className="pb-2 font-medium">Transition</th>
                      <th className="pb-2 font-medium">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {filtered.map((l) => (
                      <tr
                        key={l.audit_id}
                        onClick={() => setSelected(l)}
                        className="cursor-pointer hover:bg-slate-50"
                      >
                        <td className="py-2 font-mono text-[11px]">{l.audit_id}</td>
                        <td className="py-2 font-medium">{l.event_type}</td>
                        <td className="py-2 font-mono text-[11px]">{l.run_id || "—"}</td>
                        <td className="py-2 uppercase">{l.workflow_id || "—"}</td>
                        <td className="py-2">{l.actor}</td>
                        <td className="py-2 text-[#64748B]">
                          {l.previous_state || "—"} → {l.new_state || "—"}
                        </td>
                        <td className="py-2 text-[#64748B]">{formatTimestamp(l.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {selected ? (
            <Panel
              title={`Audit Record — ${selected.audit_id}`}
              subtitle={selected.event_type}
              action={
                <button
                  onClick={() => setSelected(null)}
                  className="rounded border border-[#E3E8EF] px-2.5 py-1 text-xs"
                >
                  Close
                </button>
              }
            >
              <pre className="max-h-96 overflow-auto rounded bg-[#0D1929] p-4 text-xs text-slate-100">
                {JSON.stringify(selected, null, 2)}
              </pre>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
