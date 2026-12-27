from __future__ import annotations

import warnings

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing


def fit_and_forecast_ets(
    train: np.ndarray,
    horizon: int,
    *,
    seasonal_periods: int = 7,
) -> tuple[np.ndarray, dict]:
    """Fit Statsmodels Exponential Smoothing; only enable seasonality if history supports it."""
    use_seasonal = len(train) >= seasonal_periods * 3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(
            np.asarray(train, dtype=float),
            trend=None,
            seasonal="add" if use_seasonal else None,
            seasonal_periods=seasonal_periods if use_seasonal else None,
            initialization_method="estimated",
        )
        fitted = model.fit(optimized=True)
        preds = np.asarray(fitted.forecast(horizon), dtype=float)
    preds = np.maximum(0.0, preds)
    return preds, {
        "seasonal": use_seasonal,
        "seasonal_periods": seasonal_periods if use_seasonal else None,
        "aic": round(float(fitted.aic), 2) if np.isfinite(fitted.aic) else None,
    }
