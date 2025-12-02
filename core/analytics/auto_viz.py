# core/analytics/auto_viz.py
from __future__ import annotations
import pandas as pd

def kpi_from_contract(df: pd.DataFrame) -> dict:
    """Compute basic KPIs from AAA contract columns (ctr,cpc,cpm,cr).
    Returns simple averages (ignoring NaN)."""
    if df is None or df.empty:
        return {"CTR": 0.0, "CPC": 0.0, "CPM": 0.0, "CR": 0.0, "Rows": 0}
    return {
        "CTR": float(df["ctr"].mean(skipna=True)) if "ctr" in df else 0.0,
        "CPC": float(df["cpc"].mean(skipna=True)) if "cpc" in df else 0.0,
        "CPM": float(df["cpm"].mean(skipna=True)) if "cpm" in df else 0.0,
        "CR":  float(df["cr"].mean(skipna=True))  if "cr"  in df else 0.0,
        "Rows": int(len(df)),
    }

def forecast_series(s: pd.Series, horizon: int = 7) -> pd.DataFrame:
    """Naive forecast: try ETS; fallback to moving average. Returns DataFrame with 'yhat' index after last date."""
    s = pd.to_numeric(s, errors="coerce")
    s = s.dropna()
    if s.empty:
        return pd.DataFrame(columns=["yhat"])
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing
        # ensure increasing index and frequency by day
        s = s.copy()
        if not isinstance(s.index, pd.DatetimeIndex):
            s.index = pd.to_datetime(s.index)
        s = s.sort_index()
        s = s.asfreq("D")
        model = ExponentialSmoothing(s, trend="add", seasonal=None, initialization_method="estimated")
        fit = model.fit(optimized=True)
        f = fit.forecast(horizon)
        return pd.DataFrame({"yhat": f})
    except Exception:
        # moving average fallback
        win = max(3, min(7, len(s)))
        avg = s.rolling(win, min_periods=1).mean().iloc[-1]
        idx = pd.date_range(start=s.index.max() + pd.Timedelta(days=1), periods=horizon, freq="D")
        return pd.DataFrame({"yhat": [avg]*horizon}, index=idx)
