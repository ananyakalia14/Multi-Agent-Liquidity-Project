export type UserRole = "treasury_analyst" | "treasury_approver" | "auditor" | "admin";

export interface AuthSession {
  access_token: string;
  username: string;
  role: UserRole;
}

export interface Entity {
  entity_id: string;
  name: string;
  base_currency: string;
  entity_type: string;
  country_code: string;
  is_synthetic: boolean;
}

export interface BankAccount {
  account_id: string;
  entity_id: string;
  account_number: string;
  account_name: string;
  account_type: string;
  currency: string;
  opening_balance: string;
  current_balance: string;
  status: string;
  is_synthetic: boolean;
}

export interface FinancialTransaction {
  transaction_id: string;
  entity_id: string;
  account_id: string;
  direction: "inflow" | "outflow";
  amount: string;
  currency: string;
  category: string;
  counterparty: string | null;
  value_date: string;
  settlement_status: string;
  is_expected: boolean;
  is_anomaly_injected: boolean;
  scenario_tag: string | null;
  is_synthetic: boolean;
}

export interface LiquidityPosition {
  position_id: string;
  entity_id: string;
  as_of_date: string;
  currency: string;
  opening_balance: string;
  total_inflows: string;
  total_outflows: string;
  net_flow: string;
  closing_balance: string;
  data_quality_status: string;
  scenario_tag: string | null;
  is_synthetic: boolean;
}

export interface FundingSource {
  source_id: string;
  entity_id: string;
  source_name: string;
  source_type: string;
  currency: string;
  capacity: string;
  min_draw_amount: string;
  unit_cost: string;
  maturity_days: number;
  settlement_lag_days: number;
  counterparty: string | null;
  counterparty_limit: string | null;
  requires_collateral: boolean;
  is_available: boolean;
  is_synthetic: boolean;
}

export interface CollateralRecord {
  collateral_id: string;
  entity_id: string;
  source_id: string | null;
  asset_code: string;
  asset_type: string;
  currency: string;
  market_value: string;
  haircut_pct: string;
  eligible_value: string;
  is_eligible: boolean;
  is_synthetic: boolean;
}

export interface StressAssessment {
  assessment_id: string;
  run_id: string;
  entity_id: string;
  currency: string;
  projected_closing_balance: string;
  stress_outflow: string;
  minimum_buffer: string;
  moderate_buffer: string;
  stressed_balance: string;
  shortfall: string;
  risk_level: "normal" | "moderate" | "high" | "critical";
  trigger_wf3: boolean;
  explanation: string | null;
  is_synthetic: boolean;
  created_at: string;
}

export interface FundingStrategy {
  strategy_id: string;
  run_id: string;
  entity_id: string;
  currency: string;
  solver_method: string;
  required_funding: string;
  unmet_requirement: string;
  total_estimated_cost: string;
  allocations_json: Array<{ source_id: string; amount: string; unit_cost: string; currency?: string }>;
  collateral_status: string;
  feasible: boolean;
  escalation_required: boolean;
  approval_required: boolean;
  simulation_only: boolean;
  warnings_json: string[];
  is_synthetic: boolean;
  created_at: string;
}

export interface ApprovalRequest {
  approval_id: string;
  run_id: string;
  entity_id: string;
  strategy_id: string | null;
  status: "pending" | "approved" | "rejected";
  approval_ref: string | null;
  requested_by: string;
  decided_by: string | null;
  decision_notes: string | null;
  decided_at: string | null;
  is_synthetic: boolean;
  created_at: string;
}

export interface TreasuryAction {
  action_id: string;
  run_id: string;
  entity_id: string;
  strategy_id: string | null;
  approval_id: string | null;
  action_type: string;
  total_amount: string;
  currency: string;
  simulation_status: string;
  simulation_only: boolean;
  live_execution_permitted: boolean;
  actions_json: Array<{ source_id: string; amount: string }>;
  is_synthetic: boolean;
  created_at: string;
}

export interface WorkflowExecution {
  execution_id: string;
  run_id: string;
  workflow_key: string;
  status: string;
  external_execution_id: string | null;
  invoke_url_configured: boolean;
  http_status_code: number | null;
  warnings: string[];
  errors: Array<Record<string, unknown>>;
  result_payload: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface AuditLog {
  audit_id: string;
  run_id: string | null;
  workflow_id: string | null;
  action_id: string | null;
  approval_reference: string | null;
  event_type: string;
  actor: string;
  previous_state: string | null;
  new_state: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AnomalyRecord {
  anomaly_id: string;
  run_id: string;
  entity_id: string;
  detected_date: string;
  anomaly_type: string;
  severity: string;
  score: string | null;
  observed_amount: string | null;
  currency: string;
  description: string | null;
  metadata: Record<string, unknown>;
}

export interface ModelVersion {
  model_version_id: string;
  model_name: string;
  model_type: string;
  version_tag: string;
  algorithm: string;
  is_active: boolean;
  metrics: Record<string, unknown>;
  metadata: Record<string, unknown>;
  created_at: string;
}
