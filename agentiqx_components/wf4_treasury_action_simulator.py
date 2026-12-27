import json
from decimal import Decimal, InvalidOperation

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data


class LiquidityOSWF4ActionSimulator(Component):
    display_name = "LiquidityOS WF4 Action Simulator"
    description = "Simulation-only treasury action validator. Live execution is permanently blocked."
    icon = "shield"
    name = "LiquidityOSWF4ActionSimulator"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="WF4 Envelope JSON",
            info="JSON envelope containing allocation and approval decision fields.",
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

            decision = p.get("decision", "pending")
            if decision not in ("pending", "approved", "rejected"):
                raise ValueError("Invalid decision")
            if decision == "approved" and not (
                p.get("approval_ref") and p.get("approved_by")
            ):
                raise ValueError("Approval reference and approver required")

            allocation = p["allocation"]
            if not isinstance(allocation, list):
                raise ValueError("Allocation must be a list")

            actions = []
            for item in allocation:
                source = item["source_id"]
                amount = Decimal(str(item["amount"]))
                if (
                    not isinstance(source, str)
                    or not source
                    or not amount.is_finite()
                    or amount <= 0
                ):
                    raise ValueError("Invalid action")
                actions.append({"source_id": source, "amount": str(amount)})

            state = {
                "pending": "pending_approval",
                "approved": "simulated",
                "rejected": "rejected",
            }[decision]

            # Safety invariant: this component NEVER verifies approval identity
            # and NEVER permits live banking execution.
            result = {
                "entity_id": envelope["entity_id"],
                "decision_input": decision,
                "state": state,
                "actions": actions,
                "simulation_only": True,
                "approval_verified": False,
                "live_execution_permitted": False,
                "approval_required": True,
            }
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf4",
                "status": "success",
                "result": result,
                "warnings": [
                    "Simulation only: approval identity must be verified by authenticated FastAPI backend JWT."
                ],
                "errors": [],
                "metadata": envelope.get("metadata", {}),
            }
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            output = {
                "run_id": None,
                "workflow_id": "wf4",
                "status": "error",
                "result": None,
                "errors": [str(exc)],
                "warnings": [],
                "metadata": {},
            }
        return Data(data=output)
