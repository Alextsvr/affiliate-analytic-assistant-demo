import pandas as pd
import yaml
from pathlib import Path

CONFIG_PATH = Path("configs/anomalies.yaml")

def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        return {"method": "ewma", "sensitivity": 3, "min_points": 5}

def detect_anomalies(df: pd.DataFrame, metric: str, group_by: str = None):
    cfg = load_config()
    if group_by and group_by in df.columns:
        results = []
        for g, subdf in df.groupby(group_by):
            res = _detect_single(subdf, metric, cfg)
            res[group_by] = g
            results.append(res)
        return pd.concat(results, ignore_index=True)
    else:
        return _detect_single(df, metric, cfg)

def _detect_single(df: pd.DataFrame, metric: str, cfg: dict):
    if metric not in df.columns or len(df) < cfg.get("min_points", 5):
        return pd.DataFrame()
    df = df.copy()
    df = df.sort_values("date")
    series = df[metric].astype(float)
    if cfg.get("method") == "ewma":
        mean_series = series.ewm(span=5).mean()
        std_series = series.ewm(span=5).std()
    else:  # z-score
        mean_series = series.expanding().mean()
        std_series = series.expanding().std()
    threshold = cfg.get("sensitivity", 3)
    df["zscore"] = (series - mean_series) / std_series.replace(0, pd.NA)
    df["is_anomaly"] = df["zscore"].abs() > threshold
    df["reason"] = df["is_anomaly"].apply(
        lambda x: f"Deviation > {threshold}σ" if x else ""
    )
    return df[df["is_anomaly"]]

