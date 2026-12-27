from __future__ import annotations

import warnings

import numpy as np
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.stattools import adfuller


def fit_and_forecast_arima(
    train: np.ndarray,
    horizon: int,
) -> tuple[np.ndarray, dict]:
    """Fit ARIMA with ADF stationarity check to determine differencing order d."""
    y = np.asarray(train, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            adf_stat, p_val, *_ = adfuller(y, autolag="AIC")
            d = 0 if p_val < 0.05 else 1
        except Exception:
            adf_stat, p_val, d = None, None, 0

        order = (1, d, 1)
        fitted = ARIMA(y, order=order).fit()
        preds = np.asarray(fitted.forecast(steps=horizon), dtype=float)

    preds = np.maximum(0.0, preds)
    return preds, {
        "order": list(order),
        "adf_pvalue": round(float(p_val), 4) if p_val is not None else None,
        "stationary_at_5pct": (p_val < 0.05) if p_val is not None else None,
        "aic": round(float(fitted.aic), 2) if np.isfinite(fitted.aic) else None,
    }
