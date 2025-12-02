# SPDX-License-Identifier: MIT
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any, Tuple
import numpy as np
import pandas as pd

try:
    from core.utils.config_loader import load_yaml
except Exception:
    import yaml
    def load_yaml(path: str) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

REQUIRED_FIELDS = [
    "date","source","campaign","adset","creative_id","geo","device",
    "impressions","clicks","spend","conversions","revenue",
]

@dataclass
class BAConfig:
    objective: str
    lookback_days: int
    min_volume: Dict[str, float]
    groupby: List[str]
    ci: Dict[str, Any]
    constraints: Dict[str, Any]
    shift_step: float
    max_total_shift: float
    guardrails: Dict[str, Any]

def _ensure_required(df: pd.DataFrame):
    missing = [c for c in REQUIRED_FIELDS if c not in df.columns]
    if missing:
        raise ValueError(f"Unified DF missing required fields: {missing}")

def _compute_kpis(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ctr"]  = np.where(df["impressions"] > 0, df["clicks"]/df["impressions"], np.nan)
    df["cr"]   = np.where(df["clicks"] > 0, df["conversions"]/df["clicks"], np.nan)
    df["ecpa"] = np.where(df["conversions"] > 0, df["spend"]/df["conversions"], np.nan)
    df["roas"] = np.where(df["spend"] > 0, df["revenue"]/df["spend"], np.nan)
    return df

def _bootstrap_ci(values: np.ndarray, alpha: float = 0.1, iters: int = 500, seed: int = 42) -> Tuple[float,float]:
    rng = np.random.default_rng(seed)
    vals = values[~np.isnan(values)]
    if len(vals) == 0:
        return (np.nan, np.nan)
    boots = np.empty(iters, dtype=float)
    n = len(vals)
    for i in range(iters):
        sample = rng.choice(vals, size=n, replace=True)
        boots[i] = np.nanmean(sample)
    low = np.nanpercentile(boots, 100*alpha/2)
    high = np.nanpercentile(boots, 100*(1-alpha/2))
    return (float(low), float(high))

def _wald_ci(values: np.ndarray, alpha: float = 0.1) -> Tuple[float,float]:
    vals = values[~np.isnan(values)]
    if len(vals) == 0:
        return (np.nan, np.nan)
    m = float(np.nanmean(vals))
    s = float(np.nanstd(vals, ddof=1))
    n = len(vals)
    z = 1.6448536269514722  # ~90% two-sided
    half = z * s / max(1, np.sqrt(n))
    return (m - half, m + half)

def _ci(series: pd.Series, method: str, alpha: float, iters: int) -> Tuple[float,float, float]:
    vals = series.astype(float).to_numpy()
    if method == "bootstrap":
        low, high = _bootstrap_ci(vals, alpha=alpha, iters=iters)
        mean = float(np.nanmean(vals)) if len(vals)>0 else np.nan
        return low, mean, high
    else:
        low, high = _wald_ci(vals, alpha=alpha)
        mean = float(np.nanmean(vals)) if len(vals)>0 else np.nan
        return low, mean, high

def analyze(df: pd.DataFrame, config_path: str = "configs/budget_advisor.yaml") -> pd.DataFrame:
    """Build budget reallocation recommendations per config.


    Returns columns: group_key, current_spend, current_share, metric_mean, ci_low, ci_high,

                     reco_share, delta_share, delta_spend, expected_effect

    """

    _ensure_required(df)
    cfg = BAConfig(**load_yaml(config_path))
    work = df.copy()
    work["date"] = pd.to_datetime(work["date"], utc=True).dt.date

    # Lookback

    if cfg.lookback_days:
        max_d = pd.to_datetime(max(work["date"]))
        lb = (max_d - pd.Timedelta(days=int(cfg.lookback_days))).date()
        work = work.loc[work["date"] >= lb]

    # Aggregate by group

    group_cols = list(dict.fromkeys(cfg.groupby))
    agg = (work.groupby(group_cols, dropna=False, as_index=False)

           .agg({

                "impressions":"sum","clicks":"sum","spend":"sum",

                "conversions":"sum","revenue":"sum"

            }))

    if agg.empty:

        return pd.DataFrame(columns=[

            "group_key","current_spend","current_share","metric_mean","ci_low","ci_high",

            "reco_share","delta_share","delta_spend","expected_effect"

        ])

    agg = _compute_kpis(agg)

    # Volume filters

    mv = cfg.min_volume or {}

    if mv.get("spend"):

        agg = agg[agg["spend"] >= mv["spend"]]

    if mv.get("clicks"):

        agg = agg[agg["clicks"] >= mv["clicks"]]

    if agg.empty:

        return pd.DataFrame()

    # Metric choice

    objective = (cfg.objective or "maximize_roas").lower()

    metric = "roas" if objective == "maximize_roas" else "ecpa"

    # Prepare time series per group for CI

    ts = (work.groupby(group_cols + ["date"], dropna=False, as_index=False)

            .agg({

                "impressions":"sum","clicks":"sum","spend":"sum",

                "conversions":"sum","revenue":"sum"

            }))

    ts = _compute_kpis(ts)

    # Current total spend & shares

    total_spend_current = float(agg["spend"].sum())

    agg["group_key"] = agg[group_cols].astype(str).agg(" | ".join, axis=1)

    agg["current_share"] = agg["spend"] / max(1e-9, total_spend_current)

    # CI per group

    rows = []

    for _, r in agg.iterrows():

        mask = (ts[group_cols] == r[group_cols].values).all(axis=1) if len(group_cols)>1 else (ts[group_cols[0]] == r[group_cols[0]])

        series = ts.loc[mask, metric]

        low, mean, high = _ci(series, method=(cfg.ci.get("method") or "bootstrap"),

                              alpha=float(cfg.ci.get("alpha", 0.1)),

                              iters=int(cfg.ci.get("iters", 500)))

        rows.append({

            "group_key": r["group_key"],

            "current_spend": float(r["spend"]),

            "current_share": float(r["current_share"]),

            "metric_mean": float(mean),

            "ci_low": float(low),

            "ci_high": float(high),

        })

    table = pd.DataFrame(rows)

    if table.empty:

        return table

    # Rank groups

    if objective == "maximize_roas":

        # Prefer groups with higher lower-bound CI

        table["rank_score"] = table["ci_low"].replace({np.nan: -np.inf})

        ascending = False

    else:  # minimize eCPA -> prefer lower upper-bound

        table["rank_score"] = -table["ci_high"].replace({np.nan: np.inf})

        ascending = False

    table = table.sort_values("rank_score", ascending=ascending).reset_index(drop=True)

    # Constraints

    target_total_spend = total_spend_current if (str(cfg.constraints.get("total_spend", "current")).lower()=="current") else float(cfg.constraints["total_spend"])

    min_share = float(cfg.constraints.get("per_group_min_share", 0.0))

    max_share = float(cfg.constraints.get("per_group_max_share", 1.0))

    step = float(cfg.shift_step or 0.05)

    max_shift_total = float(cfg.max_total_shift or 0.2)

    # Initialize recommendations with current shares

    reco = table[["group_key","current_share","current_spend","metric_mean","ci_low","ci_high"]].copy()

    reco.rename(columns={"current_share":"reco_share"}, inplace=True)

    # Iteratively shift shares in steps

    remaining_shift = max_shift_total

    # Build indices for winners/losers

    n = len(reco)

    if n == 1:

        # nothing to reallocate

        reco["delta_share"] = 0.0

        reco["delta_spend"] = 0.0

        reco["expected_effect"] = np.nan

        return _finalize(reco, objective, target_total_spend)

    winners = list(reco.index[: max(1, n//2)])  # top half
    losers = list(reco.index[min(n//2, n-1):])  # bottom half
    # ensure unique
    losers = [i for i in losers if i not in winners]
    # normalization helper
    def clamp(x):
        return float(np.clip(x, min_share, max_share))
    while remaining_shift > 0:
        moved = False
        # try to move one step from each loser to each winner (balanced)
        for w in winners:
            if remaining_shift <= 0: break
            # find a donor with share > min
            donors = [l for l in losers if reco.loc[l,"reco_share"] - step >= min_share]
            if not donors:
                continue
            donor = donors[0]
            # ensure winner can accept
            if reco.loc[w,"reco_share"] + step > max_share:
                continue
            reco.loc[w,"reco_share"] = clamp(reco.loc[w,"reco_share"] + step)
            reco.loc[donor,"reco_share"] = clamp(reco.loc[donor,"reco_share"] - step)
            remaining_shift = round(max(0.0, remaining_shift - step), 6)
            moved = True
        if not moved:
            break
    # Normalize shares to sum to 1 within tolerance
    s = float(reco["reco_share"].sum())
    if s > 0:
        reco["reco_share"] = reco["reco_share"] / s
    # Deltas & expected effect
    reco["delta_share"] = reco["reco_share"] - table["current_share"].values
    total_budget = target_total_spend
    reco["delta_spend"] = (reco["delta_share"] * total_budget).round(2)
    # Expected effect heuristic: use mean vs boundary depending on direction
    if objective == "maximize_roas":
        # assume moved budget performs at min(ci_low, mean)
        perf = np.where(np.isnan(reco["ci_low"]), reco["metric_mean"], np.minimum(reco["metric_mean"], reco["ci_low"]))
        reco["expected_effect"] = (reco["delta_spend"] * perf).round(2)
    else:
        # eCPA lower is better -> savings ~ delta_spend * (mean - ci_high)/mean (approx)
        base = reco["metric_mean"].replace(0, np.nan)
        gain = (base - reco["ci_high"]) / base
        reco["expected_effect"] = (reco["delta_spend"] * gain).round(2)
    return _finalize(reco, objective, total_budget)

def _finalize(reco: pd.DataFrame, objective: str, total_budget: float) -> pd.DataFrame:
    out = reco.copy()
    out["reco_spend"] = (out["reco_share"] * total_budget).round(2)
    cols = [
        "group_key","current_spend","current_share","metric_mean","ci_low","ci_high",
        "reco_share","reco_spend","delta_share","delta_spend","expected_effect"
    ]
    return out[cols].reset_index(drop=True)

def run(unified_df: pd.DataFrame, config_path: str = "configs/budget_advisor.yaml") -> pd.DataFrame:
    return analyze(unified_df, config_path)
