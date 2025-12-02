from __future__ import annotations
import pandas as pd
import numpy as np
from typing import Dict, Any

try:
    from core.utils.config_loader import load_yaml
except Exception:
    import yaml
    def load_yaml(path: str) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

def validate(df: pd.DataFrame, config_path: str = "configs/data_quality.yaml") -> Dict[str, Any]:
    cfg = load_yaml(config_path)
    report = {}
    # Completeness
    required = cfg.get("required_fields", [])
    completeness = {}
    for col in required:
        if col not in df.columns:
            completeness[col] = 0.0
        else:
            completeness[col] = 1 - df[col].isna().mean()
    report["completeness"] = completeness
    completeness_score = np.mean(list(completeness.values())) if completeness else 1.0

    # Types
    type_rules = cfg.get("types", {})
    type_issues = {}
    for col, rule in type_rules.items():
        if col not in df.columns:
            continue
        vals = df[col].dropna()
        if rule.startswith("int"):
            if not np.issubdtype(vals.dtype, np.integer):
                type_issues[col] = True
        elif rule.startswith("float"):
            if not np.issubdtype(vals.dtype, np.floating):
                type_issues[col] = True
        elif rule == "date":
            try:
                pd.to_datetime(vals)
            except Exception:
                type_issues[col] = True
    types_score = 1 - (len(type_issues)/len(type_rules) if type_rules else 0.0)

    # PK duplicates
    pk_fields = cfg.get("pk", [])
    pk_dupes_ratio = 0.0
    if pk_fields:
        pk_dupes_ratio = df.duplicated(subset=pk_fields).mean()
    pk_dupes_score = 1 - pk_dupes_ratio

    # Outliers
    out_cfg = cfg.get("outliers", {})
    outlier_ratio = 0.0
    if out_cfg:
        fields = out_cfg.get("fields", [])
        if fields:
            out_flags = []
            if out_cfg.get("method") == "zscore":
                z = float(out_cfg.get("z", 4.0))
                for col in fields:
                    vals = df[col].astype(float)
                    zscores = (vals - vals.mean())/vals.std(ddof=0)
                    out_flags.append((zscores.abs() > z).astype(int))
            else: # IQR
                k = float(out_cfg.get("iqr_k", 3.0))
                for col in fields:
                    vals = df[col].astype(float)
                    q1 = vals.quantile(0.25)
                    q3 = vals.quantile(0.75)
                    iqr = q3 - q1
                    mask = (vals < q1 - k*iqr) | (vals > q3 + k*iqr)
                    out_flags.append(mask.astype(int))
            if out_flags:
                outlier_ratio = np.mean(np.max(np.vstack(out_flags), axis=0))
    outlier_score = 1 - outlier_ratio

    # Weighted score
    w = cfg.get("weights", {})
    dq_score = (w.get("completeness",0)*completeness_score +
                w.get("types",0)*types_score +
                w.get("pk_dupes",0)*pk_dupes_score +
                w.get("outliers",0)*outlier_score)

    thresholds = cfg.get("thresholds", {})
    status = "ok" if dq_score >= thresholds.get("score_ok", 0.85) else "warn" if dq_score >= thresholds.get("score_warn", 0.7) else "bad"

    return {
        "completeness": completeness,
        "types_issues": type_issues,
        "pk_dupes_ratio": pk_dupes_ratio,
        "outlier_ratio": outlier_ratio,
        "dq_score": dq_score,
        "status": status
    }
