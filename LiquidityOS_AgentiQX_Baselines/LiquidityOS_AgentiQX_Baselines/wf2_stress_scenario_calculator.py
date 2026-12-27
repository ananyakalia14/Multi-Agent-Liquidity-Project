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
            closing = Decimal(str(p["projected_closing_balance"]))
            shock = Decimal(str(p["stress_outflow"]))
            minimum = Decimal(str(p["minimum_buffer"]))
            moderate = Decimal(str(p["moderate_buffer"]))
            if not all(x.is_finite() for x in (closing, shock, minimum, moderate)):
                raise ValueError("Amounts must be finite")
            if shock < 0 or minimum < 0 or moderate < minimum:
                raise ValueError(
                    "Shock and buffers must be nonnegative; moderate must be >= minimum"
                )

            stressed = closing - shock
            shortfall = max(Decimal("0"), minimum - stressed)
            level = (
                "high"
                if stressed < minimum
                else "moderate"
                if stressed < moderate
                else "normal"
            )
            result = {"entity_id": envelope["entity_id"], "risk_level": level}
            result.update(
                {"stressed_balance": str(stressed), "shortfall": str(shortfall)}
            )
            result.update(
                {
                    "projected_closing_balance": str(closing),
                    "stress_outflow": str(shock),
                }
            )
            result.update(
                {"minimum_buffer": str(minimum), "moderate_buffer": str(moderate)}
            )
            result["trigger_wf3"] = level == "high"
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf2",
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
                "Prototype: deterministic scenario; forecasting and WF3 routing not configured"
            ]
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            output = {
                "run_id": None,
                "workflow_id": "wf2",
                "status": "error",
                "result": None,
                "warnings": [],
                "errors": [str(exc)],
                "metadata": {},
            }
        return Data(data=output)
