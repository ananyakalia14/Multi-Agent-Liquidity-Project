from __future__ import annotations

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from app.ml_engine.features import LAG_FEATURE_COLUMNS, build_lag_features


def fit_and_forecast_xgboost(
    train_values: np.ndarray,
    train_dates: pd.Series,
    horizon: int,
    *,
    random_state: int = 42,
) -> tuple[np.ndarray, dict]:
    """Train lag-based XGBoost regressor with strict chronological ordering and recursive forecasts."""
    series = pd.Series(np.asarray(train_values, dtype=float))
    dates = pd.to_datetime(train_dates).reset_index(drop=True)
    feat_df = build_lag_features(series, dates)
    valid_mask = feat_df.notna().all(axis=1)
    X_train = feat_df.loc[valid_mask, LAG_FEATURE_COLUMNS]
    y_train = series.loc[valid_mask]

    if len(X_train) < 14:
        raise ValueError(
            f"Insufficient lagged training rows for XGBoost ({len(X_train)} < 14)."
        )

    model = XGBRegressor(
        n_estimators=60,
        max_depth=3,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=random_state,
        verbosity=0,
    )
    model.fit(X_train, y_train)

    # Recursive multi-step forecast using only observed + previously predicted values
    history = list(series.values)
    last_date = dates.iloc[-1]
    preds: list[float] = []
    for step in range(1, horizon + 1):
        target_date = last_date + pd.Timedelta(days=step)
        recent = np.asarray(history[-7:], dtype=float)
        row = pd.DataFrame(
            [
                {
                    "lag_1": history[-1],
                    "lag_2": history[-2],
                    "lag_3": history[-3],
                    "lag_7": history[-7],
                    "rolling_mean_7": float(np.mean(recent)),
                    "rolling_std_7": float(np.std(recent, ddof=1)) if len(recent) > 1 else 0.0,
                    "day_of_week": float(target_date.dayofweek),
                }
            ]
        )
        yhat = max(0.0, float(model.predict(row)[0]))
        preds.append(yhat)
        history.append(yhat)

    return np.asarray(preds, dtype=float), {
        "training_rows": int(len(X_train)),
        "features": LAG_FEATURE_COLUMNS,
        "random_state": random_state,
    }
