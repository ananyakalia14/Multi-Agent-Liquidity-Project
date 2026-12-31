"use client";

import { useEffect, useState } from "react";
import { Search } from "lucide-react";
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
    <AppShell title="Audit & Governance" breadcrumb="MoneyFlow / Audit & Compliance">
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : (
        <div className="space-y-6">
          <Panel
            title="Immutable Audit Ledger (Read-Only)"
            subtitle={`Showing ${filtered.length} of ${logs.length} compliance records · Click any row to inspect payload`}
            action={
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#98A2B3]" />
                <input
                  type="text"
                  placeholder="Filter by run ID, actor, event…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  className="mf-input w-64 py-1.5 pl-8"
                />
              </div>
            }
          >
            {filtered.length === 0 ? (
              <EmptyState message="No audit records match your filter." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[780px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Audit ID</th>
                      <th className="px-3 py-2.5">Event Type</th>
                      <th className="px-3 py-2.5">Run ID</th>
                      <th className="px-3 py-2.5">Workflow</th>
                      <th className="px-3 py-2.5">Actor</th>
                      <th className="px-3 py-2.5">State Transition</th>
                      <th className="px-3 py-2.5">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {filtered.map((l) => (
                      <tr
                        key={l.audit_id}
                        onClick={() => setSelected(l)}
                        className="cursor-pointer transition-colors hover:bg-[#F5F1FA]/60"
                      >
                        <td className="px-3 py-2.5 font-mono text-[11px] font-medium text-[#5B2D90]">
                          {l.audit_id}
                        </td>
                        <td className="px-3 py-2.5 font-medium text-[#101828]">{l.event_type}</td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#344054]">
                          {l.run_id || "—"}
                        </td>
                        <td className="px-3 py-2.5 font-semibold uppercase text-[#475467]">
                          {l.workflow_id || "—"}
                        </td>
                        <td className="px-3 py-2.5 text-[#344054]">{l.actor}</td>
                        <td className="px-3 py-2.5 text-[#667085]">
                          <span className="rounded bg-[#F2F4F7] px-1.5 py-0.5 font-mono text-[11px] text-[#344054]">
                            {l.previous_state || "—"}
                          </span>
                          <span className="mx-1.5 text-[#98A2B3]">→</span>
                          <span className="rounded bg-[#F5F1FA] px-1.5 py-0.5 font-mono text-[11px] text-[#5B2D90]">
                            {l.new_state || "—"}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-[#667085] tabular-nums">
                          {formatTimestamp(l.created_at)}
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
              title={`Audit Record — ${selected.audit_id}`}
              subtitle={selected.event_type}
              action={
                <button onClick={() => setSelected(null)} className="mf-btn-secondary py-1">
                  Close
                </button>
              }
            >
              <pre className="mf-code-block">{JSON.stringify(selected, null, 2)}</pre>
            </Panel>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
