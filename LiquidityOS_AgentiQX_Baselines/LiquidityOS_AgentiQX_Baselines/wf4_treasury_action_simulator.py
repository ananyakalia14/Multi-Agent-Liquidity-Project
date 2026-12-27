import json
from decimal import Decimal, InvalidOperation

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data


class CustomComponent(Component):
    display_name = "Custom Component"
    description = "Provides a starting template for building your own component."
    documentation: str = "https://docs.agentiqx.org/components-custom-components"
    icon = "code"
    name = "CustomComponent"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="Input Value",
            info="This is a custom component Input",
            value="Hello, World!",
            tool_mode=True,
        ),
    ]

    outputs = [
        Output(display_name="Output", name="output", method="build_output"),
    ]

    def build_output(self) -> Data:
        try:
            envelope = json.loads(self.input_value)
            p = envelope["payload"]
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
            result = {
                "entity_id": envelope["entity_id"],
                "decision_input": decision,
                "state": state,
            }
            result.update(
                {
                    "actions": actions,
                    "simulation_only": True,
                    "approval_verified": False,
                }
            )
            result.update(
                {"live_execution_permitted": False, "approval_required": True}
            )
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf4",
                "status": "success",
            }
            output.update(
                {
                    "result": result,
                    "errors": [],
                    "metadata": envelope.get("metadata", {}),
                }
            )
            output["warnings"] = [
                "Prototype only: no approval verification, persistence, routing or execution"
            ]
        except Exception as exc:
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
