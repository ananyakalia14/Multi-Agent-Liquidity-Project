import json
from decimal import Decimal, InvalidOperation

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data


class LiquidityOSWF2StressCalculator(Component):
    display_name = "LiquidityOS WF2 Stress Calculator"
    description = "Deterministic Decimal-based stress scenario calculator with configurable buffers."
    icon = "activity"
    name = "LiquidityOSWF2StressCalculator"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="WF2 Envelope JSON",
            info="JSON envelope containing projected_closing_balance, stress_outflow, and buffers.",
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

            critical_raw = p.get("critical_buffer")
            critical = None
            if critical_raw is not None:
                critical = Decimal(str(critical_raw))
                if not critical.is_finite() or critical < 0 or critical > minimum:
                    raise ValueError(
                        "critical_buffer must be finite, nonnegative, and <= minimum_buffer"
                    )

            stressed = closing - shock
            shortfall = max(Decimal("0"), minimum - stressed)
            if critical is not None and stressed < critical:
                level = "critical"
            elif stressed < minimum:
                level = "high"
            elif stressed < moderate:
                level = "moderate"
            else:
                level = "normal"

            result = {
                "entity_id": envelope["entity_id"],
                "risk_level": level,
                "stressed_balance": str(stressed),
                "shortfall": str(shortfall),
                "projected_closing_balance": str(closing),
                "stress_outflow": str(shock),
                "minimum_buffer": str(minimum),
                "moderate_buffer": str(moderate),
                "trigger_wf3": level in ("high", "critical"),
            }
            if critical is not None:
                result["critical_buffer"] = str(critical)

            output = {
                "run_id": envelope["run_id"],
                "workflow_id": "wf2",
                "status": "success",
                "result": result,
                "warnings": [
                    "Prototype: deterministic scenario; forecasting and WF3 routing not configured"
                ],
                "errors": [],
                "metadata": envelope.get("metadata", {}),
            }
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
