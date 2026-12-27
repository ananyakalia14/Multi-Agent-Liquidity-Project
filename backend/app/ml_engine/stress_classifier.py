from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TWO_DP = Decimal("0.01")


def _q(val: Decimal | str | float | int) -> Decimal:
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def classify_liquidity_stress(
    *,
    entity_id: str,
    projected_closing_balance: Decimal | str | float,
    stress_outflow: Decimal | str | float,
    minimum_buffer: Decimal | str | float,
    moderate_buffer: Decimal | str | float,
    critical_buffer: Decimal | str | float | None = None,
    anomaly_count: int = 0,
    escalate_on_anomaly_threshold: int = 5,
    trigger_levels: tuple[str, ...] = ("high", "critical"),
) -> dict[str, Any]:
    """Deterministic, configurable liquidity stress classifier.

    Threshold invariant: critical_buffer <= minimum_buffer <= moderate_buffer.
    Preserves backward compatibility with WF2 Stress Calculator output keys.
    """
    closing = _q(projected_closing_balance)
    shock = _q(stress_outflow)
    minimum = _q(minimum_buffer)
    moderate = _q(moderate_buffer)
    critical = _q(critical_buffer) if critical_buffer is not None else None

    if shock < 0 or minimum < 0 or moderate < minimum:
        raise ValueError(
            "stress_outflow and buffers must be nonnegative; moderate_buffer >= minimum_buffer."
        )
    if critical is not None and (critical < 0 or critical > minimum):
        raise ValueError("critical_buffer must be nonnegative and <= minimum_buffer.")

    stressed = _q(closing - shock)
    shortfall = _q(max(Decimal("0.00"), minimum - stressed))

    if critical is not None and stressed < critical:
        base_level = "critical"
    elif stressed < minimum:
        base_level = "high"
    elif stressed < moderate:
        base_level = "moderate"
    else:
        base_level = "normal"

    # Keep anomaly-based escalation separately visible (transparent, deterministic).
    anomaly_escalated = False
    final_level = base_level
    if anomaly_count >= escalate_on_anomaly_threshold and base_level == "normal":
        final_level = "moderate"
        anomaly_escalated = True

    trigger_wf3 = final_level in trigger_levels
    return {
        "entity_id": entity_id,
        "risk_level": final_level,
        "base_risk_level": base_level,
        "anomaly_escalated": anomaly_escalated,
        "stressed_balance": str(stressed),
        "shortfall": str(shortfall),
        "projected_closing_balance": str(closing),
        "stress_outflow": str(shock),
        "minimum_buffer": str(minimum),
        "moderate_buffer": str(moderate),
        **({"critical_buffer": str(critical)} if critical is not None else {}),
        "trigger_wf3": trigger_wf3,
        "recommended_next_workflow": "wf3" if trigger_wf3 else "monitor",
        "stress_factors": {
            "shortfall_vs_minimum": str(shortfall),
            "anomaly_count": anomaly_count,
            "anomaly_escalation_threshold": escalate_on_anomaly_threshold,
            "buffer_hierarchy": "critical <= minimum <= moderate",
        },
    }
