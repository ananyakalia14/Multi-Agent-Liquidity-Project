from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_registry import AgentRegistry
from app.agents.definitions.funding_agent import create_funding_agent
from app.agents.definitions.liquidity_agent import create_liquidity_agent
from app.agents.definitions.stress_agent import create_stress_agent
from app.agents.definitions.treasury_agent import create_treasury_agent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.orchestration_models import OrchestrationRun
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.schemas.agent_result import AgentResult
from app.agents.tools.liquidity_tools import build_liquidity_tool_registry
from app.agents.tools.stress_tools import build_stress_tool_registry
from app.agents.tools.funding_tools import build_funding_tool_registry
from app.agents.tools.treasury_tools import build_treasury_tool_registry
from app.agents.tracing.trace_service import TraceService
from app.core.jwt_auth import AuthenticatedUser
from app.db.models import AnalysisRun
from app.services.orchestrator import ensure_entity, record_audit_event

OrchestrationMode = Literal[
    "analyse_only",
    "funding_analysis",
    "prepare_approval",
    "simulate_approved_action",
]

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"running", "failed"},
    "running": {"liquidity_analysis_completed", "approved", "rejected", "failed"},
    "liquidity_analysis_completed": {"stress_analysis_completed", "partially_completed", "failed"},
    "stress_analysis_completed": {"funding_analysis_completed", "completed", "partially_completed", "failed"},
    "funding_analysis_completed": {"approval_pending", "completed", "partially_completed", "failed"},
    "approval_pending": {"approved", "rejected", "completed", "failed"},
    "approved": {"simulation_completed", "failed"},
    "rejected": {"completed"},
    "simulation_completed": {"completed"},
    "partially_completed": set(),
    "completed": set(),
    "failed": set(),
}


class InvalidStateTransitionError(ValueError):
    """Raised on illegal deterministic orchestration state transition."""


def transition_state(run: OrchestrationRun, target: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(run.current_state, set())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Illegal state transition '{run.current_state}' -> '{target}'."
        )
    run.current_state = target
    run.updated_at = datetime.now(timezone.utc)


class OrchestrationRequest(BaseModel):
    entity_id: str = Field(default="BANK-DEMO-001", min_length=1, max_length=128)
    mode: OrchestrationMode = "analyse_only"
    idempotency_key: str | None = Field(default=None, max_length=128)
    run_reconciliation: bool = False
    run_forecast: bool = False
    run_anomaly_detection: bool = False
    horizon_days: Literal[1, 3, 7, 14] = 7
    projected_closing_balance: Decimal | None = None
    stress_outflow: Decimal = Field(default=Decimal("40000000.00"), ge=0)
    minimum_buffer: Decimal = Field(default=Decimal("80000000.00"), ge=0)
    moderate_buffer: Decimal = Field(default=Decimal("95000000.00"), ge=0)
    critical_buffer: Decimal | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    approval_id: str | None = Field(default=None, max_length=128)
    include_agent_explanations: bool = Field(
        default=False,
        description="When true, calls the configured Ollama agents for narrative summaries per stage.",
    )


class AgentOrchestrator:
    """Deterministic central multi-agent orchestrator for LiquidityOS WF1 -> WF4."""

    def __init__(self, registry: AgentRegistry | None = None) -> None:
        self.registry = registry or AgentRegistry()

    async def execute(self, request: AgentRequest) -> AgentResult:
        agent = self.registry.get(request.agent_id)
        return await agent.run(request)

    async def _optional_explain(
        self,
        *,
        include: bool,
        agent: Any,
        prompt: str,
        ctx: AgentContext,
        run_id: str,
    ) -> dict[str, Any]:
        if not include:
            return {"status": "skipped"}
        try:
            res: AgentResult = await agent.run(
                AgentRequest(agent_id=agent.agent_id, input=prompt, context=ctx, run_id=run_id)
            )
            return {
                "status": res.status,
                "trace_id": res.trace_id,
                "tool_calls_count": res.tool_calls_count,
                "iterations": res.iterations,
                "output": res.final_output,
                "error_code": res.error_code,
            }
        except Exception as exc:
            return {"status": "llm_unavailable", "error": str(exc)}

    async def run_workflow(
        self,
        *,
        db: Session,
        user: AuthenticatedUser,
        req: OrchestrationRequest,
        llm_provider: OllamaProvider | None = None,
    ) -> OrchestrationRun:
        # Idempotency check
        if req.idempotency_key:
            existing = (
                db.execute(
                    select(OrchestrationRun).where(
                        OrchestrationRun.idempotency_key == req.idempotency_key
                    )
                )
                .scalars()
                .first()
            )
            if existing is not None:
                return existing

        ensure_entity(db, req.entity_id, is_synthetic=True)
        run_id = f"ORCH-{uuid4().hex[:12].upper()}"
        corr_id = f"CORR-{uuid4().hex[:10].upper()}"
        is_auditor = user.role == "auditor"

        if is_auditor and req.mode != "analyse_only":
            raise PermissionError("Auditor role is read-only and may only run 'analyse_only'.")

        # Create backing analysis_run row so WF1-WF4 FK constraints link cleanly.
        db.add(
            AnalysisRun(
                run_id=run_id,
                entity_id=req.entity_id,
                status="running",
                orchestration_mode="backend",
                scenario=f"orchestrator:{req.mode}",
                is_synthetic=True,
                input_payload=req.model_dump(mode="json"),
            )
        )
        orch = OrchestrationRun(
            orchestration_run_id=run_id,
            correlation_id=corr_id,
            idempotency_key=req.idempotency_key,
            entity_id=req.entity_id,
            mode=req.mode,
            requested_by=user.username,
            requested_role=user.role,
            current_state="pending",
            stages_json={},
            trace_ids_json={},
            simulation_only=True,
            live_execution_permitted=False,
            is_synthetic=True,
        )
        db.add(orch)
        db.flush()

        stages: dict[str, Any] = {}
        trace_ids: dict[str, str] = {}
        ctx = AgentContext(
            user_id=user.username,
            user_role=user.role,
            entity_id=req.entity_id,
            workflow_execution_id=run_id,
            correlation_id=corr_id,
        )
        trace_svc = TraceService(db)

        def save_and_audit(event_type: str, prev: str, new: str, details: dict[str, Any] | None = None) -> None:
            orch.stages_json = dict(stages)
            orch.trace_ids_json = dict(trace_ids)
            record_audit_event(
                db,
                run_id=run_id,
                workflow_id="orchestrator",
                event_type=event_type,
                actor=user.username,
                previous_state=prev,
                new_state=new,
                details={"mode": req.mode, "correlation_id": corr_id, **(details or {})},
            )
            db.commit()

        try:
            prev = orch.current_state
            transition_state(orch, "running")
            save_and_audit("orchestration_started", prev, "running")

            # --- Mode D: simulate_approved_action ---
            if req.mode == "simulate_approved_action":
                if not req.approval_id:
                    raise ValueError("approval_id is required for mode='simulate_approved_action'.")
                wf4_reg = build_treasury_tool_registry(
                    db=db,
                    authorised_entity_id=req.entity_id,
                    authenticated_user=user.username,
                    authenticated_role=user.role,
                    allow_proposal_creation=False,
                    allow_simulation_execution=True,
                )
                validation = await wf4_reg.get("validate_treasury_action").execute_validated(
                    {"entity_id": req.entity_id, "approval_id": req.approval_id}
                )
                if not validation.get("valid"):
                    stages["wf4"] = {"status": "blocked", "validation": validation}
                    orch.error_stage = "wf4"
                    orch.error_message = "; ".join(validation.get("reasons") or ["Not approved."])
                    transition_state(orch, "failed")
                    save_and_audit("orchestration_failed", "running", "failed", {"stage": "wf4"})
                    return orch

                transition_state(orch, "approved")
                sim = await wf4_reg.get("simulate_approved_action").execute_validated(
                    {"entity_id": req.entity_id, "approval_id": req.approval_id}
                )
                stages["wf4"] = {"status": "simulated", "validation": validation, "simulation": sim}
                transition_state(orch, "simulation_completed")
                transition_state(orch, "completed")
                save_and_audit("orchestration_completed", "running", "completed", {"action_id": sim.get("action_id")})
                return orch

            # --- Stage 1: WF1 Liquidity Intelligence ---
            wf1_reg = build_liquidity_tool_registry(
                db=db,
                authorised_entity_id=req.entity_id,
                allow_reconciliation_execution=(req.run_reconciliation and not is_auditor),
            )
            pos = await wf1_reg.get("get_liquidity_position").execute_validated({"entity_id": req.entity_id})
            recon = None
            if req.run_reconciliation and not is_auditor:
                recon = await wf1_reg.get("run_liquidity_reconciliation").execute_validated(
                    {"entity_id": req.entity_id, "currency": req.currency}
                )
            wf1_agent = create_liquidity_agent(
                db=db,
                authorised_entity_id=req.entity_id,
                llm_provider=llm_provider,
                allow_reconciliation_execution=False,
                trace_service=trace_svc,
            )
            wf1_note = await self._optional_explain(
                include=(req.include_agent_explanations and llm_provider is not None),
                agent=wf1_agent,
                prompt=f"Summarize verified WF1 position for {req.entity_id}: {pos.get('total_available_liquidity')} {pos.get('currency')}.",
                ctx=ctx,
                run_id=run_id,
            )
            if wf1_note.get("trace_id"):
                trace_ids["wf1"] = wf1_note["trace_id"]
            stages["wf1"] = {"status": "completed", "position": pos, "reconciliation": recon, "agent_commentary": wf1_note}
            transition_state(orch, "liquidity_analysis_completed")
            save_and_audit("orchestration_stage_completed", "running", "liquidity_analysis_completed", {"stage": "wf1"})

            # --- Stage 2: WF2 Stress Intelligence ---
            wf2_reg = build_stress_tool_registry(
                db=db,
                authorised_entity_id=req.entity_id,
                allow_analytical_execution=(not is_auditor),
            )
            forecast_data = (
                await wf2_reg.get("run_liquidity_forecast").execute_validated(
                    {"entity_id": req.entity_id, "horizon_days": req.horizon_days, "minimum_buffer": str(req.minimum_buffer)}
                )
                if (req.run_forecast and not is_auditor)
                else await wf2_reg.get("get_liquidity_forecast").execute_validated({"entity_id": req.entity_id})
            )
            anomalies_data = (
                await wf2_reg.get("run_liquidity_anomaly_detection").execute_validated({"entity_id": req.entity_id})
                if (req.run_anomaly_detection and not is_auditor)
                else await wf2_reg.get("get_liquidity_anomalies").execute_validated({"entity_id": req.entity_id})
            )

            closing_val = req.projected_closing_balance
            if closing_val is None:
                latest_daily = (pos or {}).get("latest_daily_position") or {}
                closing_val = Decimal(
                    str(latest_daily.get("closing_balance") or pos.get("total_available_liquidity") or "0.00")
                )

            stress_res = (
                await wf2_reg.get("assess_liquidity_stress").execute_validated(
                    {
                        "entity_id": req.entity_id,
                        "projected_closing_balance": str(closing_val),
                        "stress_outflow": str(req.stress_outflow),
                        "minimum_buffer": str(req.minimum_buffer),
                        "moderate_buffer": str(req.moderate_buffer),
                        "critical_buffer": str(req.critical_buffer) if req.critical_buffer is not None else None,
                        "currency": req.currency,
                        "anomaly_count": int(anomalies_data.get("anomaly_count") or 0),
                    }
                )
                if not is_auditor
                else await wf2_reg.get("get_stress_assessment").execute_validated({"entity_id": req.entity_id})
            )
            wf2_agent = create_stress_agent(
                db=db,
                authorised_entity_id=req.entity_id,
                llm_provider=llm_provider,
                allow_analytical_execution=False,
                trace_service=trace_svc,
            )
            wf2_note = await self._optional_explain(
                include=(req.include_agent_explanations and llm_provider is not None),
                agent=wf2_agent,
                prompt=f"Explain WF2 stress assessment for {req.entity_id}: risk_level={stress_res.get('risk_level')}, shortfall={stress_res.get('shortfall')}.",
                ctx=ctx,
                run_id=run_id,
            )
            if wf2_note.get("trace_id"):
                trace_ids["wf2"] = wf2_note["trace_id"]
            stages["wf2"] = {
                "status": "completed",
                "forecast": forecast_data,
                "anomalies": anomalies_data,
                "stress_assessment": stress_res,
                "agent_commentary": wf2_note,
            }
            transition_state(orch, "stress_analysis_completed")
            save_and_audit("orchestration_stage_completed", "liquidity_analysis_completed", "stress_analysis_completed", {"stage": "wf2"})

            if req.mode == "analyse_only":
                transition_state(orch, "completed")
                save_and_audit("orchestration_completed", "stress_analysis_completed", "completed")
                return orch

            # --- Stage 3: WF3 Funding Optimisation ---
            wf3_reg = build_funding_tool_registry(
                db=db,
                authorised_entity_id=req.entity_id,
                allow_optimisation_execution=True,
                parent_run_id=run_id,
            )
            shortfall = Decimal(str(stress_res.get("shortfall") or "0.00"))
            bridge_info = await wf3_reg.get("get_funding_requirements_from_stress").execute_validated(
                {"entity_id": req.entity_id, "stress_run_id": stress_res.get("run_id"), "currency": req.currency}
            )
            funding_res = await wf3_reg.get("optimise_funding_strategy").execute_validated(
                {"entity_id": req.entity_id, "required_funding": str(shortfall), "currency": req.currency}
            )
            wf3_agent = create_funding_agent(
                db=db,
                authorised_entity_id=req.entity_id,
                llm_provider=llm_provider,
                allow_optimisation_execution=False,
                trace_service=trace_svc,
            )
            wf3_note = await self._optional_explain(
                include=(req.include_agent_explanations and llm_provider is not None),
                agent=wf3_agent,
                prompt=f"Explain WF3 funding strategy {funding_res.get('strategy_id')} for shortfall {shortfall} {req.currency}.",
                ctx=ctx,
                run_id=run_id,
            )
            if wf3_note.get("trace_id"):
                trace_ids["wf3"] = wf3_note["trace_id"]
            stages["wf3"] = {
                "status": "completed",
                "bridge": bridge_info,
                "optimisation": funding_res,
                "agent_commentary": wf3_note,
            }
            transition_state(orch, "funding_analysis_completed")
            save_and_audit("orchestration_stage_completed", "stress_analysis_completed", "funding_analysis_completed", {"stage": "wf3"})

            if req.mode == "funding_analysis":
                transition_state(orch, "completed")
                save_and_audit("orchestration_completed", "funding_analysis_completed", "completed")
                return orch

            # --- Stage 4: WF4 Prepare Approval (never auto-approves or simulates!) ---
            wf4_reg = build_treasury_tool_registry(
                db=db,
                authorised_entity_id=req.entity_id,
                authenticated_user=user.username,
                authenticated_role=user.role,
                allow_proposal_creation=True,
                allow_simulation_execution=False,
            )
            prep = await wf4_reg.get("prepare_treasury_action").execute_validated(
                {
                    "entity_id": req.entity_id,
                    "strategy_id": funding_res["strategy_id"],
                    "notes": f"Prepared by orchestrator run {run_id}; awaiting human approval.",
                }
            )
            wf4_agent = create_treasury_agent(
                db=db,
                authorised_entity_id=req.entity_id,
                authenticated_user=user.username,
                authenticated_role=user.role,
                llm_provider=llm_provider,
                trace_service=trace_svc,
            )
            wf4_note = await self._optional_explain(
                include=(req.include_agent_explanations and llm_provider is not None),
                agent=wf4_agent,
                prompt=f"Summarize pending approval {prep.get('approval_id')} for strategy {funding_res.get('strategy_id')}.",
                ctx=ctx,
                run_id=run_id,
            )
            if wf4_note.get("trace_id"):
                trace_ids["wf4"] = wf4_note["trace_id"]
            stages["wf4"] = {
                "status": "approval_pending",
                "approval": prep,
                "agent_commentary": wf4_note,
                "simulation_only": True,
                "live_execution_permitted": False,
            }
            transition_state(orch, "approval_pending")
            save_and_audit("orchestration_approval_pending", "funding_analysis_completed", "approval_pending", {"approval_id": prep.get("approval_id")})
            return orch

        except Exception as exc:
            # Preserve any completed earlier stages honestly!
            orch.error_message = str(exc)
            target = "partially_completed" if stages else "failed"
            if target in ALLOWED_TRANSITIONS.get(orch.current_state, set()):
                transition_state(orch, target)
            else:
                orch.current_state = "failed"
            orch.stages_json = dict(stages)
            orch.trace_ids_json = dict(trace_ids)
            record_audit_event(
                db,
                run_id=run_id,
                workflow_id="orchestrator",
                event_type="orchestration_failed",
                actor=user.username,
                new_state=orch.current_state,
                details={"error": str(exc)},
            )
            db.commit()
            return orch
