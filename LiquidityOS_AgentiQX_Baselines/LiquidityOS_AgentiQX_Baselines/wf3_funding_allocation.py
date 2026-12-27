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
            need = Decimal(str(p["shortfall"]))
            if not need.is_finite() or need < 0:
                raise ValueError("Shortfall must be finite and nonnegative")

            options = []
            seen = set()
            for source in p["sources"]:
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

            result = {"entity_id": envelope["entity_id"], "shortfall": str(need)}
            result.update(
                {
                    "allocation": allocation,
                    "unmet": str(remaining),
                    "total_cost": str(total),
                }
            )
            result.update(
                {"feasible": remaining == 0, "escalate": remaining > 0}
            )
            result.update({"simulation_only": True, "approval_required": True})
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf3",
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
                "Prototype: no collateral constraints, integrations or approval workflow"
            ]
        except Exception as exc:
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
