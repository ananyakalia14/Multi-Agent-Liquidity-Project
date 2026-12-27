import json

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data
from agentiqx.schema.message import Message


class LiquidityOSEnvelopeValidator(Component):
    display_name = "LiquidityOS Envelope Validator"
    description = "Validate a LiquidityOS integration envelope and return structured routing outputs."
    icon = "shield-check"
    name = "LiquidityOSEnvelopeValidator"

    inputs = [
        MessageTextInput(name="input_value", display_name="Envelope"),
    ]

    outputs = [
        Output(
            display_name="Result",
            name="output",
            method="build_output",
            group_outputs=True,
        ),
        Output(
            display_name="Route Key",
            name="route_key",
            method="build_route_key",
            group_outputs=True,
        ),
        Output(
            display_name="Validated Envelope",
            name="validated_envelope",
            method="build_validated_envelope",
            group_outputs=True,
        ),
    ]

    def _validate(self) -> tuple[dict, dict | None]:
        """Parse and validate the envelope once per call, avoiding duplicate JSON parsing."""
        try:
            obj = json.loads(self.input_value)
            if not isinstance(obj, dict):
                raise ValueError("Envelope must be an object")

            required = (
                "run_id",
                "workflow_id",
                "event_type",
                "timestamp",
                "entity_id",
                "payload",
                "metadata",
            )
            errors = ["Missing " + key for key in required if key not in obj]
            errors += [
                key + " must be an object"
                for key in ("payload", "metadata")
                if key in obj and not isinstance(obj[key], dict)
            ]
            errors += [
                key + " must be a nonempty string"
                for key in required[:5]
                if key in obj
                and (not isinstance(obj[key], str) or not obj[key].strip())
            ]

            result = {
                "run_id": obj.get("run_id"),
                "workflow_id": obj.get("workflow_id"),
                "status": "error" if errors else "success",
                "result": obj.get("payload") if not errors else None,
                "warnings": [],
                "errors": errors,
                "metadata": obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {},
            }
            return result, (None if errors else obj)
        except (ValueError, TypeError) as exc:
            result = {
                "run_id": None,
                "workflow_id": None,
                "status": "error",
                "result": None,
                "warnings": [],
                "errors": [str(exc)],
                "metadata": {},
            }
            return result, None

    def build_output(self) -> Data:
        result, _ = self._validate()
        self.status = result
        return Data(data=result)

    def checked_envelope(self) -> dict:
        result, parsed = self._validate()
        self.status = result
        if result.get("status") != "success" or parsed is None:
            raise ValueError("Invalid envelope")
        return parsed

    def build_route_key(self) -> Message:
        result, _ = self._validate()
        self.status = result
        return Message(
            text=(result["workflow_id"] if result["status"] == "success" else "invalid")
        )

    def build_validated_envelope(self) -> Message:
        return Message(text=json.dumps(self.checked_envelope()))
