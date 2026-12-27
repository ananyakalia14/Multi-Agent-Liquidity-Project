"use client";

import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { AgentExecutionPanel } from "@/components/shared/AgentExecutionPanel";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  StatusBadge,
} from "@/components/shared/ui";
import { useAuth } from "@/lib/auth/AuthContext";
import {
  decideApproval,
  fetchApprovals,
  fetchTreasuryActions,
  simulateTreasuryAction,
} from "@/lib/api";
import { formatCurrency, formatTimestamp } from "@/lib/formatting";
import type { ApprovalRequest, TreasuryAction } from "@/types";

export default function TreasuryPage() {
  const { selectedEntityId, session } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [actions, setActions] = useState<TreasuryAction[]>([]);

  function reload() {
    setLoading(true);
    setError(null);
    Promise.all([fetchApprovals(selectedEntityId), fetchTreasuryActions(selectedEntityId)])
      .then(([apr, act]) => {
        setApprovals(apr);
        setActions(act);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load treasury actions"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    reload();
  }, [selectedEntityId]);

  const canDecide = session?.role === "treasury_approver" || session?.role === "admin";
  const canSimulate =
    session?.role === "treasury_analyst" ||
    session?.role === "treasury_approver" ||
    session?.role === "admin";

  async function handleDecision(approvalId: string, decision: "approved" | "rejected") {
    if (!window.confirm(`Confirm ${decision.toUpperCase()} for ${approvalId}?`)) return;
    setError(null);
    setNotice(null);
    try {
      await decideApproval(approvalId, decision, `${decision} via Treasury Action Centre`);
      setNotice(`Recorded ${decision} for ${approvalId} as ${session?.username}.`);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed");
    }
  }

  async function handleSimulate(approvalId: string) {
    setError(null);
    setNotice(null);
    try {
      const res = await simulateTreasuryAction(approvalId);
      setNotice(`Simulation recorded: ${String(res.action_id)} (live execution blocked).`);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed");
    }
  }

  return (
    <AppShell
      title="Treasury Action Centre"
      breadcrumb="LiquidityOS / Treasury Action Centre"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-3 rounded-md border border-[#C4E4D5] bg-[#EEF8F3] px-4 py-2.5 text-xs font-medium text-[#16845B]">
            <ShieldCheck className="h-4 w-4" />
            <span>Simulation only</span>
            <span>•</span>
            <span>No real money transferred</span>
            <span>•</span>
            <span>No live collateral movement</span>
          </div>

          {error ? <ErrorState message={error} /> : null}
          {notice ? (
            <div className="rounded border border-[#C4E4D5] bg-[#EEF8F3] px-4 py-2.5 text-xs text-[#16845B]">
              {notice}
            </div>
          ) : null}

          <Panel
            title="Approval Queue"
            subtitle={
              canDecide
                ? `Signed in as ${session?.username} (${session?.role})`
                : "Sign in as treasury_approver or admin to approve/reject requests"
            }
          >
            {approvals.length === 0 ? (
              <EmptyState message="No approval requests recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Approval ID</th>
                      <th className="pb-2 font-medium">Strategy</th>
                      <th className="pb-2 font-medium">Requested By</th>
                      <th className="pb-2 font-medium">Decided By</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {approvals.map((a) => (
                      <tr key={a.approval_id}>
                        <td className="py-2.5 font-mono text-[11px]">{a.approval_id}</td>
                        <td className="py-2.5 font-mono text-[11px]">{a.strategy_id || "—"}</td>
                        <td className="py-2.5">{a.requested_by}</td>
                        <td className="py-2.5">{a.decided_by || "—"}</td>
                        <td className="py-2.5">
                          <StatusBadge label={a.status} />
                        </td>
                        <td className="py-2.5">
                          <div className="flex items-center gap-2">
                            {a.status === "pending" && canDecide ? (
                              <>
                                <button
                                  onClick={() => handleDecision(a.approval_id, "approved")}
                                  className="rounded bg-[#16845B] px-2.5 py-1 text-[11px] font-medium text-white hover:opacity-90"
                                >
                                  Approve
                                </button>
                                <button
                                  onClick={() => handleDecision(a.approval_id, "rejected")}
                                  className="rounded bg-[#C54848] px-2.5 py-1 text-[11px] font-medium text-white hover:opacity-90"
                                >
                                  Reject
                                </button>
                              </>
                            ) : null}
                            {a.status === "approved" && canSimulate ? (
                              <button
                                onClick={() => handleSimulate(a.approval_id)}
                                className="rounded bg-[#14243A] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#1E3350]"
                              >
                                Simulate Action
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <AgentExecutionPanel
            title="Treasury Coordination Agent (WF4)"
            endpoint="/agents/treasury/run"
            defaultPrompt="List pending approval requests and summarize simulated treasury actions. Remember simulation only."
          />

          <Panel title="Simulated Treasury Actions" subtitle={`${actions.length} simulation-only records`}>
            {actions.length === 0 ? (
              <EmptyState message="No simulated treasury actions recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E3E8EF] text-[#64748B]">
                      <th className="pb-2 font-medium">Action ID</th>
                      <th className="pb-2 font-medium">Approval ID</th>
                      <th className="pb-2 text-right font-medium">Total Amount</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">Live Execution</th>
                      <th className="pb-2 font-medium">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E3E8EF]">
                    {actions.map((act) => (
                      <tr key={act.action_id}>
                        <td className="py-2 font-mono text-[11px]">{act.action_id}</td>
                        <td className="py-2 font-mono text-[11px]">{act.approval_id || "—"}</td>
                        <td className="py-2 text-right tabular-nums">
                          {formatCurrency(act.total_amount, act.currency)}
                        </td>
                        <td className="py-2">
                          <StatusBadge label={act.simulation_status} />
                        </td>
                        <td className="py-2 font-medium text-[#16845B]">
                          {act.live_execution_permitted ? "Permitted" : "Blocked"}
                        </td>
                        <td className="py-2 text-[#64748B]">{formatTimestamp(act.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>
      )}
    </AppShell>
  );
}
