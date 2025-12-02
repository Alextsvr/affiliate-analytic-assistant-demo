
from __future__ import annotations
import pandas as pd, numpy as np
from dataclasses import dataclass
from typing import Tuple, Dict

@dataclass
class ForecastResult:
    history: pd.DataFrame
    forecast: pd.DataFrame
    metrics: Dict[str, float]

def _ensure_daily(df: pd.DataFrame, date_col: str, value_col: str) -> pd.Series:
    s = pd.to_datetime(df[date_col], errors="coerce")
    m = pd.Series(df[value_col].astype(float).values, index=s)
    m = m[~m.index.isna()]
    if m.empty:
        return m
    m = m.resample("D").sum().asfreq("D").fillna(0.0)
    return m

def _damped_trend_forecast(y: np.ndarray, h: int, alpha=0.3, beta=0.1, phi=0.98) -> Tuple[np.ndarray, float, float]:
    """Simple Holt's linear method with damping. Returns fitted values and last level/trend."""
    if len(y) == 0:
        return np.array([]), 0.0, 0.0
    L = y[0]
    b = (y[1] - y[0]) if len(y) > 1 else 0.0
    fitted = np.zeros_like(y, dtype=float)
    for t in range(len(y)):
        yhat = L + phi * b
        fitted[t] = yhat
        e = y[t] - yhat
        L = alpha * y[t] + (1 - alpha) * (L + phi * b)
        b = beta * (L - (L - phi * b)) + (1 - beta) * phi * b
    return fitted, L, b

def _weekly_seasonal_component(y: pd.Series) -> np.ndarray:
    if len(y) < 7:
        return np.zeros(7, dtype=float)
    dow = y.index.dayofweek
    vals = y.values
    means = np.zeros(7, dtype=float)
    for d in range(7):
        mask = (dow == d)
        means[d] = vals[mask].mean() if mask.any() else 0.0
    means -= means.mean()  # center
    return means

def _build_intervals(residuals: np.ndarray, h: int, conf: float) -> Tuple[float, float]:
    if len(residuals) < 10:
        # Fallback: scale std with sqrt(h)
        std = np.std(residuals) if len(residuals) else 1.0
        z = {0.5:0.0, 0.8:1.282, 0.9:1.645, 0.95:1.96}.get(round(conf,2), 1.96)
        return -z*std*np.sqrt(max(h,1)), z*std*np.sqrt(max(h,1))
    lo = np.quantile(residuals, (1-conf)/2)
    hi = np.quantile(residuals, 1 - (1-conf)/2)
    # Inflate with sqrt(h) to account for horizon
    scale = np.sqrt(max(h,1))
    return lo*scale, hi*scale

def forecast_quantiles(
    df: pd.DataFrame,
    date_col: str = "date",
    value_col: str = "revenue",
    history_days: int = 60,
    horizon: int = 7,
    conf: float = 0.95
) -> ForecastResult:
    """Lightweight quantile forecast (theta-lite: damped trend + weekly seasonality + residual quantiles)."""
    # History window
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df = df.dropna(subset=[date_col])
    cutoff = (df[date_col].max() - pd.Timedelta(days=history_days-1)) if history_days>0 else df[date_col].min()
    dfw = df[df[date_col] >= cutoff]

    y = _ensure_daily(dfw, date_col, value_col)
    if y.empty:
        return ForecastResult(history=pd.DataFrame(), forecast=pd.DataFrame(), metrics={"n":0})

    # Decompose components
    fitted, L, b = _damped_trend_forecast(y.values, horizon)
    seasonal = _weekly_seasonal_component(y)

    # In-sample residuals
    resid = (y.values - fitted)

    # Forecast path
    idx_future = pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    dow_future = idx_future.dayofweek
    seasonal_future = np.array([seasonal[d] for d in dow_future])
    # Damped trend accumulation
    trend_path = np.array([sum((phi:=0.98)**k for k in range(1, i+1)) * b for i in range(1, horizon+1)])
    base = L + trend_path
    yhat = base + seasonal_future

    # Intervals via residual quantiles
    lo_off, hi_off = zip(*[_build_intervals(resid, h=i, conf=conf) for i in range(1, horizon+1)])
    lo = yhat + np.array(lo_off)
    hi = yhat + np.array(hi_off)

    fc = pd.DataFrame({
        "date": idx_future,
        "yhat": yhat,
        f"q{int((1-conf)/2*100):02d}": lo,
        "q50": yhat,
        f"q{int((1-(1-conf)/2)*100):02d}": hi,
    })

    # Backtest (1-step ahead) on last min(28, len(y)//2) points
    steps = int(min(28, max(1, len(y)//2)))
    mape_vals = []
    cov_hits = []
    for i in range(steps):
        y_train = y.iloc[:-steps + i] if steps > 0 else y
        if len(y_train) < 7:
            continue
        fit_i, L_i, b_i = _damped_trend_forecast(y_train.values, 1)
        resid_i = (y_train.values - fit_i)
        seasonal_i = _weekly_seasonal_component(y_train)
        dow = y.index[-steps + i].dayofweek
        yhat1 = L_i + 0.98 * b_i + seasonal_i[dow]
        lo1, hi1 = _build_intervals(resid_i, h=1, conf=conf)
        lo1 = yhat1 + lo1; hi1 = yhat1 + hi1
        y_true = y.iloc[-steps + i]
        mape_vals.append(abs((y_true - yhat1)/y_true) if y_true != 0 else 0.0)
        cov_hits.append(1.0 if (min(lo1, hi1) <= y_true <= max(lo1, hi1)) else 0.0)
    metrics = {
        "n": int(len(y)),
        "mape": float(np.mean(mape_vals)) if mape_vals else None,
        "coverage": float(np.mean(cov_hits)) if cov_hits else None,
        "history_days": int(history_days),
    }
    return ForecastResult(history=y.reset_index().rename(columns={"index":"date", 0:value_col}), forecast=fc, metrics=metrics)
