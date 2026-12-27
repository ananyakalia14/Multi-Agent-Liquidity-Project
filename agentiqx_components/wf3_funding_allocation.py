import json
from decimal import Decimal, InvalidOperation

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data


class LiquidityOSWF3FundingAllocator(Component):
    display_name = "LiquidityOS WF3 Funding Allocator"
    description = "Deterministic Decimal greedy least-unit-cost funding allocation baseline."
    icon = "layers"
    name = "LiquidityOSWF3FundingAllocator"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="WF3 Envelope JSON",
            info="JSON envelope containing shortfall and eligible funding sources.",
            value="{}",
            tool_mode=True,
        ),
    ]

    outputs = [
        Output(display_name="Output", name="output", method="build_output"),
    ]

    def build_output(self) -> Data:
        try:
            envelope = json.loads(self.input_value)
            if not isinstance(envelope, dict):
                raise ValueError("Envelope must be a JSON object")
            p = envelope["payload"]
            if not isinstance(p, dict):
                raise ValueError("payload must be a JSON object")

            need = Decimal(str(p["shortfall"]))
            if not need.is_finite() or need < 0:
                raise ValueError("Shortfall must be finite and nonnegative")

            sources = p["sources"]
            if not isinstance(sources, list):
                raise ValueError("sources must be a list")

            options = []
            seen = set()
            for source in sources:
                sid = source["source_id"]
                cap = Decimal(str(source["capacity"]))
                rate = Decimal(str(source["unit_cost"]))
                if not isinstance(sid, str) or not sid or sid in seen:
                    raise ValueError("Source IDs must be unique strings")
                if not cap.is_finite() or not rate.is_finite() or cap < 0 or rate < 0:
                    raise ValueError("Invalid capacity or cost")
                seen.add(sid)
                options.append((rate, sid, cap))

            remaining = need
            allocation = []
            total = Decimal("0")
            for rate, sid, cap in sorted(options):
                take = min(remaining, cap)
                if take > 0:
                    allocation.append(
                        {
                            "source_id": sid,
                            "amount": str(take),
                            "unit_cost": str(rate),
                        }
                    )
                    total += take * rate
                    remaining -= take

            result = {
                "entity_id": envelope["entity_id"],
                "shortfall": str(need),
                "allocation": allocation,
                "unmet": str(remaining),
                "total_cost": str(total),
                "feasible": remaining == 0,
                "escalate": remaining > 0,
                "collateral_constraints_status": "not_evaluated",
                "simulation_only": True,
                "approval_required": True,
            }
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf3",
                "status": "success",
                "result": result,
                "warnings": [
                    "Baseline greedy allocation: collateral constraints not evaluated; use backend LP/MILP solver for full optimisation."
                ],
                "errors": [],
                "metadata": envelope.get("metadata", {}),
            }
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            output = {
                "run_id": None,
                "workflow_id": "wf3",
                "status": "error",
                "result": None,
                "errors": [str(exc)],
                "warnings": [],
                "metadata": {},
            }
        return Data(data=output)
