from __future__ import annotations

import numpy as np


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, RMSE, and zero-safe WAPE (%) on chronological holdout predictions."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    errors = np.abs(yt - yp)
    mae = float(np.mean(errors))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    denom = float(np.sum(np.abs(yt)))
    wape = float((np.sum(errors) / denom) * 100.0) if denom > 1e-9 else 0.0
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "wape_pct": round(wape, 4),
    }


def forecast_naive(train: np.ndarray, horizon: int) -> np.ndarray:
    """Naive persistence baseline: repeat the last observed training value."""
    last_val = float(train[-1])
    return np.full(shape=horizon, fill_value=last_val, dtype=float)
