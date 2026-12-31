"use client";

import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { AgentExecutionPanel } from "@/components/shared/AgentExecutionPanel";
import {
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  NoticeBanner,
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

  const pendingCount = approvals.filter((a) => a.status === "pending").length;
  const approvedCount = approvals.filter((a) => a.status === "approved").length;
  const rejectedCount = approvals.filter((a) => a.status === "rejected").length;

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
      breadcrumb="MoneyFlow / WF4 — Governance & Simulation"
    >
      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-[#ABEFC6] bg-[#ECFDF3] px-4 py-2.5 text-xs font-medium text-[#067647]">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span>Simulation-only governance</span>
            <span className="text-[#75E0A7]">•</span>
            <span>No live money transfers</span>
            <span className="text-[#75E0A7]">•</span>
            <span>No live collateral movement</span>
          </div>

          {error ? <ErrorState message={error} /> : null}
          {notice ? <NoticeBanner tone="success" message={notice} /> : null}

          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <KpiCard title="Pending Approvals" value={String(pendingCount)} tone={pendingCount > 0 ? "warning" : "default"} subtitle="Awaiting human decision" />
            <KpiCard title="Approved" value={String(approvedCount)} tone="success" subtitle="Ready for simulation" />
            <KpiCard title="Rejected" value={String(rejectedCount)} tone={rejectedCount > 0 ? "danger" : "default"} subtitle="Declined proposals" />
            <KpiCard title="Simulated Actions" value={String(actions.length)} subtitle="Audit-logged executions" />
          </div>

          <Panel
            title="Approval Queue"
            subtitle={
              canDecide
                ? `Signed in as ${session?.username} (${session?.role.replaceAll("_", " ")}) — Separation of duties enforced server-side`
                : "Sign in as treasury_approver or admin to approve or reject requests"
            }
          >
            {approvals.length === 0 ? (
              <EmptyState message="No approval requests recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Approval ID</th>
                      <th className="px-3 py-2.5">Strategy</th>
                      <th className="px-3 py-2.5">Requested By</th>
                      <th className="px-3 py-2.5">Decided By</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {approvals.map((a) => {
                      const isSelfRequest = Boolean(
                        session?.username &&
                          a.requested_by &&
                          session.username === a.requested_by
                      );
                      return (
                      <tr key={a.approval_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-3 font-mono text-[11px] font-medium text-[#101828]">
                          {a.approval_id}
                        </td>
                        <td className="px-3 py-3 font-mono text-[11px] text-[#475467]">
                          {a.strategy_id || "—"}
                        </td>
                        <td className="px-3 py-3 text-[#344054]">{a.requested_by}</td>
                        <td className="px-3 py-3 text-[#475467]">{a.decided_by || "—"}</td>
                        <td className="px-3 py-3">
                          <StatusBadge label={a.status} />
                        </td>
                        <td className="px-3 py-3 text-right">
                          <div className="flex flex-col items-end gap-1">
                            <div className="inline-flex items-center justify-end gap-2">
                              {a.status === "pending" && canDecide ? (
                                <>
                                  <button
                                    disabled={isSelfRequest}
                                    title={
                                      isSelfRequest
                                        ? "You cannot approve or reject your own request. A different authorised approver is required."
                                        : undefined
                                    }
                                    onClick={() => handleDecision(a.approval_id, "approved")}
                                    className="rounded-md bg-[#067647] px-2.5 py-1 text-[11px] font-semibold text-white transition-colors hover:bg-[#055F3A] disabled:cursor-not-allowed disabled:opacity-45"
                                  >
                                    Approve
                                  </button>
                                  <button
                                    disabled={isSelfRequest}
                                    title={
                                      isSelfRequest
                                        ? "You cannot approve or reject your own request. A different authorised approver is required."
                                        : undefined
                                    }
                                    onClick={() => handleDecision(a.approval_id, "rejected")}
                                    className="rounded-md border border-[#FECDCA] bg-[#FEF3F2] px-2.5 py-1 text-[11px] font-semibold text-[#B42318] transition-colors hover:bg-[#FEE4E2] disabled:cursor-not-allowed disabled:opacity-45"
                                  >
                                    Reject
                                  </button>
                                </>
                              ) : null}
                              {a.status === "approved" && canSimulate ? (
                                <button
                                  onClick={() => handleSimulate(a.approval_id)}
                                  className="mf-btn-primary px-2.5 py-1 text-[11px]"
                                >
                                  Simulate Action
                                </button>
                              ) : null}
                            </div>
                            {a.status === "pending" && canDecide && isSelfRequest ? (
                              <span className="max-w-[260px] text-right text-[10px] leading-tight text-[#B54708]">
                                You cannot approve or reject your own request. A different authorised approver is required.
                              </span>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                      );
                    })}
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

          <Panel
            title="Simulated Treasury Actions"
            subtitle={`${actions.length} simulation-only record(s)`}
          >
            {actions.length === 0 ? (
              <EmptyState message="No simulated treasury actions recorded." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs">
                  <thead>
                    <tr className="mf-table-head">
                      <th className="px-3 py-2.5">Action ID</th>
                      <th className="px-3 py-2.5">Approval ID</th>
                      <th className="px-3 py-2.5 text-right">Total Amount</th>
                      <th className="px-3 py-2.5">Simulation Status</th>
                      <th className="px-3 py-2.5">Live Execution</th>
                      <th className="px-3 py-2.5">Created</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAECF0]">
                    {actions.map((act) => (
                      <tr key={act.action_id} className="hover:bg-[#F9FAFB]">
                        <td className="px-3 py-2.5 font-mono text-[11px] font-medium text-[#101828]">
                          {act.action_id}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-[#475467]">
                          {act.approval_id || "—"}
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold text-[#101828] tabular-nums">
                          {formatCurrency(act.total_amount, act.currency)}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge label={act.simulation_status} />
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge
                            label={act.live_execution_permitted ? "warning" : "ok"}
                          />
                        </td>
                        <td className="px-3 py-2.5 text-[#667085]">
                          {formatTimestamp(act.created_at)}
                        </td>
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
