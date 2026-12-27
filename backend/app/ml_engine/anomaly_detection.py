from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.ml_engine.features import build_anomaly_features


def detect_anomalies(
    df: pd.DataFrame,
    *,
    contamination: float = 0.05,
    random_state: int = 42,
) -> list[dict[str, Any]]:
    """Run Isolation Forest on daily liquidity features with interpretable explanations.

    Anomalies are statistical outliers — NEVER interpreted as confirmed fraud.
    """
    feat_df = build_anomaly_features(df)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(feat_df.values)

    model = IsolationForest(
        contamination=contamination,
        random_state=random_state,
        n_estimators=150,
    )
    preds = model.fit_predict(X_scaled)
    scores = model.decision_function(X_scaled)  # lower = more anomalous

    inflow_mean = float(df["inflows"].mean())
    inflow_std = float(df["inflows"].std(ddof=0)) or 1.0
    outflow_mean = float(df["outflows"].mean())
    outflow_std = float(df["outflows"].std(ddof=0)) or 1.0

    anomalies: list[dict[str, Any]] = []
    for idx in range(len(df)):
        if preds[idx] != -1:
            continue
        row = df.iloc[idx]
        inflow_z = (float(row["inflows"]) - inflow_mean) / inflow_std
        outflow_z = (float(row["outflows"]) - outflow_mean) / outflow_std
        score = float(scores[idx])

        if outflow_z >= 1.5:
            anomaly_type = "outflow_spike"
            observed_amount = Decimal(str(round(float(row["outflows"]), 2)))
            desc = (
                f"Statistical outflow outlier: outflows={row['outflows']:.2f} "
                f"(+{outflow_z:.2f} std vs mean {outflow_mean:.2f})."
            )
        elif inflow_z <= -1.5:
            anomaly_type = "inflow_drop"
            observed_amount = Decimal(str(round(float(row["inflows"]), 2)))
            desc = (
                f"Statistical inflow drop: inflows={row['inflows']:.2f} "
                f"({inflow_z:.2f} std vs mean {inflow_mean:.2f})."
            )
        else:
            anomaly_type = "net_movement_outlier"
            observed_amount = Decimal(str(round(float(row["net_flow"]), 2)))
            desc = (
                f"Statistical cash-flow outlier: net_flow={row['net_flow']:.2f}, "
                f"inflow_z={inflow_z:.2f}, outflow_z={outflow_z:.2f}."
            )

        severity = "high" if score < -0.10 else ("moderate" if score < -0.03 else "low")
        anomalies.append(
            {
                "detected_date": row["date"].date(),
                "anomaly_type": anomaly_type,
                "severity": severity,
                "score": Decimal(str(score)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                "observed_amount": observed_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "currency": row["currency"],
                "description": desc,
                "metadata_json": {
                    "inflow_z": round(inflow_z, 3),
                    "outflow_z": round(outflow_z, 3),
                    "tx_count": int(row["tx_count"]),
                    "injected_scenario_tag": row["scenario_tag"],
                    "interpretation_note": "Statistical anomaly only; not confirmed fraud.",
                },
            }
        )

    anomalies.sort(key=lambda a: float(a["score"]))
    return anomalies
