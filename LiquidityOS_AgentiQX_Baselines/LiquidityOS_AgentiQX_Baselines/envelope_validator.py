import json

from agentiqx.custom.custom_component.component import Component
from agentiqx.io import MessageTextInput, Output
from agentiqx.schema.data import Data
from agentiqx.schema.message import Message


class EnvelopeValidator(Component):
    display_name = "LiquidityOS Envelope Validator"
    description = "Validate an integration envelope and return a structured result."
    name = "LiquidityOSEnvelopeValidator"

    inputs = [
        MessageTextInput(name="input_value", display_name="Envelope")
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

    def build_output(self) -> Data:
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

            result = dict(
                run_id=obj.get("run_id"),
                workflow_id=obj.get("workflow_id"),
            )
            result.update(
                status="error" if errors else "success",
                result=obj.get("payload") if not errors else None,
            )
            result.update(
                warnings=[],
                errors=errors,
                metadata=(
                    obj.get("metadata")
                    if isinstance(obj.get("metadata"), dict)
                    else {}
                ),
            )
        except (ValueError, TypeError) as exc:
            result = dict(
                run_id=None,
                workflow_id=None,
                status="error",
                result=None,
                warnings=[],
                errors=[str(exc)],
                metadata={},
            )

        self.status = result
        return Data(data=result)

    def checked_envelope(self):
        result = self.build_output().data
        if result.get("status") != "success":
            raise ValueError("Invalid envelope")
        return json.loads(self.input_value)

    def build_route_key(self) -> Message:
        result = self.build_output().data
        return Message(
            text=(
                result["workflow_id"]
                if result["status"] == "success"
                else "invalid"
            )
        )

    def build_validated_envelope(self) -> Message:
        return Message(text=json.dumps(self.checked_envelope()))
