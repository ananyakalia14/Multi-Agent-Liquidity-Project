import { apiRequest } from "./client";
import type {
  AnomalyRecord,
  ApprovalRequest,
  AuditLog,
  AuthSession,
  BankAccount,
  CollateralRecord,
  Entity,
  FinancialTransaction,
  FundingSource,
  FundingStrategy,
  LiquidityPosition,
  ModelVersion,
  StressAssessment,
  TreasuryAction,
  UserRole,
  WorkflowExecution,
} from "@/types";

export const loginToken = (username: string, role: UserRole, password?: string) =>
  apiRequest<AuthSession>("/auth/token", {
    method: "POST",
    body: JSON.stringify({ username, role, password }),
  });

export const fetchHealth = () =>
  apiRequest<{
    status: string;
    database_status: string;
    live_banking_execution_enabled: boolean;
  }>("/health");

export const fetchAgentiQXHealth = () =>
  apiRequest<{
    status: string;
    message: string;
    workflows: Array<{ workflow_key: string; ready: boolean; flow_id_configured: boolean }>;
  }>("/integrations/agentiqx/health");

export const fetchEntities = () => apiRequest<Entity[]>("/entities");

export const fetchAccounts = (entityId: string) =>
  apiRequest<BankAccount[]>(`/entities/${encodeURIComponent(entityId)}/accounts`);

export const fetchTransactions = (entityId: string, limit = 200) =>
  apiRequest<FinancialTransaction[]>(
    `/entities/${encodeURIComponent(entityId)}/transactions?limit=${limit}`
  );

export const fetchLiquidityPositions = (entityId: string, limit = 90) =>
  apiRequest<LiquidityPosition[]>(
    `/entities/${encodeURIComponent(entityId)}/liquidity-positions?limit=${limit}`
  );

export const fetchFundingSources = (entityId: string) =>
  apiRequest<FundingSource[]>(`/entities/${encodeURIComponent(entityId)}/funding-sources`);

export const fetchCollateral = (entityId: string) =>
  apiRequest<CollateralRecord[]>(`/entities/${encodeURIComponent(entityId)}/collateral`);

export const runReconciliation = (entityId: string, asOfDate?: string) =>
  apiRequest<Record<string, unknown>>("/reconciliation/run", {
    method: "POST",
    body: JSON.stringify({
      entity_id: entityId,
      as_of_date: asOfDate || null,
      currency: "USD",
    }),
  });

export const runForecast = (entityId: string, horizonDays: 1 | 3 | 7 | 14) =>
  apiRequest<Record<string, unknown>>(
    "/ml/forecast",
    {
      method: "POST",
      body: JSON.stringify({ entity_id: entityId, horizon_days: horizonDays }),
    },
    60000
  );

export const fetchModels = () => apiRequest<ModelVersion[]>("/models");

export const fetchAnomalies = (entityId?: string) =>
  apiRequest<AnomalyRecord[]>(
    entityId ? `/ml/anomalies?entity_id=${encodeURIComponent(entityId)}` : "/ml/anomalies"
  );

export const runAnomalyDetection = (entityId: string, contamination = 0.05) =>
  apiRequest<Record<string, unknown>>(
    "/ml/anomalies/detect",
    {
      method: "POST",
      body: JSON.stringify({ entity_id: entityId, contamination }),
    },
    60000
  );

export const fetchStressAssessments = (entityId?: string) =>
  apiRequest<StressAssessment[]>(
    entityId
      ? `/stress-assessments?entity_id=${encodeURIComponent(entityId)}`
      : "/stress-assessments"
  );

export const fetchFundingStrategies = (entityId?: string) =>
  apiRequest<FundingStrategy[]>(
    entityId
      ? `/funding-strategies?entity_id=${encodeURIComponent(entityId)}`
      : "/funding-strategies"
  );

export const compareFunding = (payload: {
  entity_id: string;
  required_funding: string;
  currency: string;
  evaluate_collateral: boolean;
  max_settlement_lag_days?: number | null;
  min_maturity_days?: number | null;
}) =>
  apiRequest<Record<string, unknown>>("/funding/compare", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const runStressAssessment = (payload: {
  entity_id: string;
  projected_closing_balance: string;
  stress_outflow: string;
  minimum_buffer: string;
  moderate_buffer: string;
  critical_buffer?: string | null;
  currency: string;
  anomaly_count: number;
}) =>
  apiRequest<Record<string, unknown>>("/stress/assess", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const optimiseFunding = (payload: {
  entity_id: string;
  required_funding: string;
  currency: string;
  evaluate_collateral: boolean;
  create_approval_request: boolean;
  requested_by: string;
}) =>
  apiRequest<Record<string, unknown>>("/funding/optimise", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchApprovals = (entityId?: string) =>
  apiRequest<ApprovalRequest[]>(
    entityId ? `/approvals?entity_id=${encodeURIComponent(entityId)}` : "/approvals"
  );

export const decideApproval = (
  approvalId: string,
  decision: "approved" | "rejected",
  decisionNotes?: string
) =>
  apiRequest<Record<string, unknown>>(`/approvals/${encodeURIComponent(approvalId)}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision, decision_notes: decisionNotes || null }),
  });

export const simulateTreasuryAction = (approvalId: string) =>
  apiRequest<Record<string, unknown>>("/treasury/actions/simulate", {
    method: "POST",
    body: JSON.stringify({ approval_id: approvalId }),
  });

export const fetchTreasuryActions = (entityId?: string) =>
  apiRequest<TreasuryAction[]>(
    entityId
      ? `/treasury-actions?entity_id=${encodeURIComponent(entityId)}`
      : "/treasury-actions"
  );

export const fetchWorkflowExecutions = () =>
  apiRequest<WorkflowExecution[]>("/workflows/executions?limit=100");

export const fetchAuditLogs = (limit = 200) =>
  apiRequest<AuditLog[]>(`/audit-logs?limit=${limit}`);

export interface OrchestrationRunDTO {
  orchestration_run_id: string;
  correlation_id: string;
  entity_id: string;
  mode: string;
  requested_by: string;
  requested_role: string;
  current_state: string;
  stages: Record<string, unknown>;
  trace_ids: Record<string, string>;
  error_stage: string | null;
  error_message: string | null;
  simulation_only: boolean;
  live_execution_permitted: boolean;
  is_synthetic: boolean;
  created_at: string;
  updated_at: string;
}

export const startOrchestration = (payload: {
  entity_id: string;
  mode: "analyse_only" | "funding_analysis" | "prepare_approval" | "simulate_approved_action";
  stress_outflow?: string;
  minimum_buffer?: string;
  moderate_buffer?: string;
  approval_id?: string;
  include_agent_explanations?: boolean;
}) =>
  apiRequest<OrchestrationRunDTO>(
    "/orchestrator/analyze",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    1230000
  );

export const fetchOrchestrationRuns = (entityId?: string) =>
  apiRequest<OrchestrationRunDTO[]>(
    entityId
      ? `/orchestrator/runs?entity_id=${encodeURIComponent(entityId)}`
      : "/orchestrator/runs"
  );

export const fetchLlmHealth = () =>
  apiRequest<Record<string, unknown>>("/settings/llm/health");

export interface AgentTraceSummary {
  trace_id: string;
  agent_id: string;
  status: string;
  iterations: number;
  tool_calls_count: number;
  error_code: string | null;
  started_at: string;
  completed_at: string | null;
}

export const fetchAgentTraces = (limit = 100) =>
  apiRequest<AgentTraceSummary[]>(`/agents/traces?limit=${limit}`);
