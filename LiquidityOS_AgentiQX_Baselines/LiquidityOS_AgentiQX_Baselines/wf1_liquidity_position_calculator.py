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
            opening = Decimal(str(p["opening_balance"]))
            inflows = Decimal(str(p["expected_inflows"]))
            outflows = Decimal(str(p["expected_outflows"]))
            if (
                not all(x.is_finite() for x in (opening, inflows, outflows))
                or inflows < 0
                or outflows < 0
            ):
                raise ValueError("Amounts must be finite and flows nonnegative")

            net = inflows - outflows
            result = {
                "entity_id": envelope["entity_id"],
                "opening_balance": str(opening),
                "expected_inflows": str(inflows),
                "expected_outflows": str(outflows),
                "net_projected_flow": str(net),
                "projected_closing_balance": str(opening + net),
            }
            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf1",
                "status": "success",
                "result": result,
                "warnings": [
                    "Prototype: account-level reconciliation and data quality checks are not configured"
                ],
                "errors": [],
                "metadata": envelope.get("metadata", {}),
            }
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            output = {
                "run_id": None,
                "workflow_id": "wf1",
                "status": "error",
                "result": None,
                "warnings": [],
                "errors": [str(exc)],
                "metadata": {},
            }
        return Data(data=output)
