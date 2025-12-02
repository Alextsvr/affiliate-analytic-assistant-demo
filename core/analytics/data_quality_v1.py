# Data Quality v1 — configurable checks + quality score
# Comments in English

from __future__ import annotations
import numpy as np
import pandas as pd
from pathlib import Path
import yaml

CFG_PATH = Path("configs/data_quality.yaml")

def _load_cfg() -> dict:
    if CFG_PATH.exists():
        with CFG_PATH.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

def _robust_z(s: pd.Series) -> pd.Series:
    s = pd.to_numeric(s, errors="coerce")
    med = s.median(skipna=True)
    mad = (s - med).abs().median(skipna=True)
    if not np.isfinite(mad) or mad == 0:
        mad = 1.0
    return (s - med) / (1.4826 * mad)

def analyze(df: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a long-form table of issues with columns:
    category, issue, count, severity, details
    plus a single 'score' value in the first row representing the overall quality score (0..100).
    """
    cfg = _load_cfg()
    issues = []

    # 1) Schema: required fields
    req = cfg.get("required_fields", [])
    cols = set(df.columns)
    for c in req:
        if c not in cols:
            issues.append({"category":"schema","issue":f"missing_column:{c}","count":1,"severity":"high","details":""})

    # 2) Types + missing
    exp_types = cfg.get("expected_types", {})
    # date parse
    if "date" in df.columns:
        dts = pd.to_datetime(df["date"], errors="coerce", utc=True)
        n_bad = int(dts.isna().sum())
        if n_bad>0:
            issues.append({"category":"types","issue":"bad_date_parse","count":n_bad,"severity":"high","details":""})
        n_future = int((dts.dt.date > pd.Timestamp.utcnow().date()).sum())
        if n_future>0:
            issues.append({"category":"range","issue":"future_dates","count":n_future,"severity":"medium","details":""})
    # column-level nulls and rough type hints
    thr_missing = float(cfg.get("thresholds",{}).get("max_missing_pct", 10.0))
    for c in df.columns:
        nnull = int(df[c].isna().sum())
        if nnull>0:
            pct = 100.0 * nnull / max(len(df),1)
            sev = "medium" if c in req else "low"
            if pct > thr_missing: sev = "high"
            issues.append({"category":"nulls","issue":f"nulls_in:{c}","count":nnull,"severity":sev,"details":f"{pct:.1f}%"})
        et = exp_types.get(c)
        if et == "number":
            bad = int(pd.to_numeric(df[c], errors="coerce").isna().sum())
            if bad>0:
                issues.append({"category":"types","issue":f"non_numeric:{c}","count":bad,"severity":"medium","details":""})

    # 3) Keys / duplicates
    pk = [c for c in cfg.get("primary_key", []) if c in df.columns]
    if pk:
        dups = int(df.duplicated(subset=pk, keep=False).sum())
        if dups>0:
            issues.append({"category":"keys","issue":"duplicates_on_pk","count":dups,"severity":"high","details":",".join(pk)})

    # 4) Ranges & negatives + Outliers
    num_fields = [c for c in cfg.get("numeric_fields", []) if c in df.columns]
    for c in num_fields:
        s = pd.to_numeric(df[c], errors="coerce")
        neg = int((s < 0).sum())
        if neg>0:
            issues.append({"category":"range","issue":f"negative_{c}","count":neg,"severity":"high","details":""})
        out = cfg.get("outliers",{})
        method = out.get("method","robust_z")
        if method == "robust_z":
            z = _robust_z(s)
            thr = float(out.get("z",3.5))
            cnt = int((z.abs() >= thr).sum())
        else:
            q1,q3 = s.quantile([0.25,0.75])
            iqr = float(q3 - q1) if np.isfinite(q3 - q1) else 0.0
            if iqr == 0: 
                cnt = 0
            else:
                k = float(out.get("iqr_k",3.0))
                lo, hi = q1 - k*iqr, q3 + k*iqr
                cnt = int(((s < lo) | (s > hi)).sum())
        if cnt>0:
            issues.append({"category":"outliers","issue":f"outliers_{c}","count":cnt,"severity":"medium","details":method})

    rep = pd.DataFrame(issues)
    if rep.empty:
        return pd.DataFrame([{"category":"summary","issue":"ok","count":0,"severity":"none","details":"","score":100}])

    # 5) Score: subtract weighted penalties
    weights = cfg.get("weights", {})
    penalty = 0.0
    for _, r in rep.iterrows():
        penalty += float(weights.get(r["category"], 1.0)) * int(r["count"])
    score = max(0, int(round(100 - penalty)))
    rep["score"] = None
    rep.loc[rep.index.min(), "score"] = score
    return rep
