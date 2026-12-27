from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.ml_engine.arima_model import fit_and_forecast_arima
from app.ml_engine.ets_model import fit_and_forecast_ets
from app.ml_engine.evaluation import compute_metrics, forecast_naive
from app.ml_engine.xgboost_model import fit_and_forecast_xgboost


def evaluate_and_select_model(
    values: np.ndarray,
    dates: pd.Series,
    horizon: int,
    *,
    val_size: int = 14,
) -> tuple[str, np.ndarray, dict[str, Any]]:
    """Chronologically evaluate naive, ETS, ARIMA, and XGBoost; pick lowest holdout MAE.

    Never selects a complex model over a simpler one unless validation MAE improves.
    """
    n = len(values)
    effective_val = min(val_size, max(7, n // 5))
    train_vals = values[:-effective_val]
    test_vals = values[-effective_val:]
    train_dates = dates.iloc[:-effective_val].reset_index(drop=True)

    candidates: dict[str, dict[str, Any]] = {}

    # 1. Naive baseline
    naive_pred = forecast_naive(train_vals, effective_val)
    candidates["naive_baseline"] = {
        "metrics": compute_metrics(test_vals, naive_pred),
        "info": {"method": "last_value_persistence"},
    }

    # 2. ETS
    try:
        ets_pred, ets_info = fit_and_forecast_ets(train_vals, effective_val)
        candidates["ets"] = {"metrics": compute_metrics(test_vals, ets_pred), "info": ets_info}
    except Exception as exc:
        candidates["ets"] = {"metrics": None, "error": str(exc)}

    # 3. ARIMA
    try:
        arima_pred, arima_info = fit_and_forecast_arima(train_vals, effective_val)
        candidates["arima"] = {"metrics": compute_metrics(test_vals, arima_pred), "info": arima_info}
    except Exception as exc:
        candidates["arima"] = {"metrics": None, "error": str(exc)}

    # 4. XGBoost (lagged)
    try:
        xgb_pred, xgb_info = fit_and_forecast_xgboost(train_vals, train_dates, effective_val)
        candidates["xgboost"] = {"metrics": compute_metrics(test_vals, xgb_pred), "info": xgb_info}
    except Exception as exc:
        candidates["xgboost"] = {"metrics": None, "error": str(exc)}

    # Pick lowest holdout MAE among successfully evaluated candidates
    scored = [
        (name, data["metrics"]["mae"], data["metrics"]["rmse"])
        for name, data in candidates.items()
        if data.get("metrics") is not None
    ]
    scored.sort(key=lambda item: (item[1], item[2], item[0]))
    best_model = scored[0][0]

    # Refit winning model on FULL available history to produce forward horizon forecast
    if best_model == "ets":
        final_preds, final_info = fit_and_forecast_ets(values, horizon)
    elif best_model == "arima":
        final_preds, final_info = fit_and_forecast_arima(values, horizon)
    elif best_model == "xgboost":
        final_preds, final_info = fit_and_forecast_xgboost(values, dates.reset_index(drop=True), horizon)
    else:
        final_preds = forecast_naive(values, horizon)
        final_info = {"method": "last_value_persistence"}

    return (
        best_model,
        final_preds,
        {
            "validation_window_days": effective_val,
            "training_observations": n,
            "selected_model": best_model,
            "selected_model_info": final_info,
            "candidates": candidates,
        },
    )
