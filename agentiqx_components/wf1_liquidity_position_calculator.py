import json
from decimal import Decimal, InvalidOperation

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data


class LiquidityOSWF1PositionCalculator(Component):
    display_name = "LiquidityOS WF1 Position Calculator"
    description = "Deterministic Decimal-based liquidity position reconstruction calculator."
    icon = "calculator"
    name = "LiquidityOSWF1PositionCalculator"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="WF1 Envelope JSON",
            info="JSON envelope containing run_id, entity_id, and payload financial amounts.",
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

            opening = Decimal(str(p["opening_balance"]))
            inflows = Decimal(str(p["expected_inflows"]))
            outflows = Decimal(str(p["expected_outflows"]))
            if (
                not all(x.is_finite() for x in (opening, inflows, outflows))
                or inflows < 0
                or outflows < 0
            ):
                raise ValueError("Amounts must be finite and flows nonnegative")

            currency = p.get("currency")
            warnings = [
                "Prototype: account-level reconciliation and data quality checks are not configured"
            ]
            if currency is not None:
                if not isinstance(currency, str) or len(currency.strip()) != 3:
                    raise ValueError("currency must be a 3-letter ISO code")
                currency = currency.strip().upper()

            net = inflows - outflows
            result = {
                "entity_id": envelope["entity_id"],
                "opening_balance": str(opening),
                "expected_inflows": str(inflows),
                "expected_outflows": str(outflows),
                "net_projected_flow": str(net),
                "projected_closing_balance": str(opening + net),
            }
            if currency:
                result["currency"] = currency

            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf1",
                "status": "success",
                "result": result,
                "warnings": warnings,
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
