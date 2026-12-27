from __future__ import annotations

import pandas as pd

LAG_FEATURE_COLUMNS = [
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_7",
    "rolling_mean_7",
    "rolling_std_7",
    "day_of_week",
]


def build_lag_features(series: pd.Series, dates: pd.Series) -> pd.DataFrame:
    """Create strictly past-only lagged features (zero future data leakage)."""
    s = series.astype(float).reset_index(drop=True)
    d = pd.to_datetime(dates).reset_index(drop=True)
    shifted = s.shift(1)
    feats = pd.DataFrame(
        {
            "lag_1": shifted,
            "lag_2": s.shift(2),
            "lag_3": s.shift(3),
            "lag_7": s.shift(7),
            "rolling_mean_7": shifted.rolling(window=7, min_periods=1).mean(),
            "rolling_std_7": shifted.rolling(window=7, min_periods=2).std().fillna(0.0),
            "day_of_week": d.dt.dayofweek.astype(float),
        }
    )
    return feats


def build_anomaly_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute interpretable daily feature matrix for Isolation Forest."""
    out = pd.DataFrame(index=df.index)
    out["tx_count"] = df["tx_count"].astype(float)
    out["inflows"] = df["inflows"].astype(float)
    out["outflows"] = df["outflows"].astype(float)
    out["net_flow"] = df["net_flow"].astype(float)
    out["avg_tx_amount"] = df["avg_tx_amount"].astype(float)
    out["balance_change"] = df["closing_balance"].astype(float) - df["opening_balance"].astype(float)
    out["inflow_roll_mean_7"] = out["inflows"].shift(1).rolling(7, min_periods=1).mean().fillna(out["inflows"].mean())
    out["outflow_roll_mean_7"] = out["outflows"].shift(1).rolling(7, min_periods=1).mean().fillna(out["outflows"].mean())
    out["inflow_volatility_7"] = out["inflows"].shift(1).rolling(7, min_periods=2).std().fillna(0.0)
    out["outflow_volatility_7"] = out["outflows"].shift(1).rolling(7, min_periods=2).std().fillna(0.0)
    return out
