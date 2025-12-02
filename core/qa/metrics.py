# -*- coding: utf-8 -*-
"""
Helpers for KPI verification in QA3.
Assumes the unified schema fields are present OR can be normalized:
date, source, campaign, adset, creative_id, geo, device, impressions, clicks, spend, conversions, revenue
"""
from __future__ import annotations
from pathlib import Path
from typing import List, Dict, Any
import math

import pandas as pd

REQUIRED_NUMERIC = ["impressions", "clicks", "spend", "conversions", "revenue"]

def load_df_flexible(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    suf = p.suffix.lower()
    if suf in [".parquet", ".pq"]:
        df = pd.read_parquet(p)
    elif suf in [".csv"]:
        df = pd.read_csv(p)
    elif suf in [".json"]:
        df = pd.read_json(p)
    elif suf in [".jsonl", ".ndjson"]:
        df = pd.read_json(p, lines=True)
    else:
        # try jsonl as default
        try:
            df = pd.read_json(p, lines=True)
        except Exception:
            df = pd.read_parquet(p)  # may still fail with a clear error
    # Normalize columns to lower-case
    df.columns = [str(c).strip() for c in df.columns]
    # Ensure numeric fields exist; if KPI columns already present, keep them
    for c in REQUIRED_NUMERIC:
        if c not in df.columns:
            df[c] = 0.0
    return df

def _safe_div(a: float, b: float) -> float:
    if b == 0 or pd.isna(a) or pd.isna(b):
        return 0.0
    return float(a) / float(b)

def compute_kpis(df: pd.DataFrame, group_keys: List[str]) -> pd.DataFrame:
    if not group_keys:
        group_keys = ["source", "campaign"]
    # fill missing numeric
    for c in REQUIRED_NUMERIC:
        if c not in df.columns:
            df[c] = 0.0
    # aggregate
    g = df.groupby(group_keys, dropna=False)[REQUIRED_NUMERIC].sum().reset_index()
    # KPIs
    g["CTR"] = g.apply(lambda r: _safe_div(r["clicks"], r["impressions"]), axis=1)
    g["CR"] = g.apply(lambda r: _safe_div(r["conversions"], r["clicks"]), axis=1)
    g["eCPC"] = g.apply(lambda r: _safe_div(r["spend"], r["clicks"]), axis=1)
    g["eCPA"] = g.apply(lambda r: _safe_div(r["spend"], r["conversions"]), axis=1)
    g["ROAS"] = g.apply(lambda r: _safe_div(r["revenue"], r["spend"]), axis=1)
    g["ROI"] = g.apply(lambda r: _safe_div(r["revenue"] - r["spend"], r["spend"]), axis=1)
    return g

KPI_FIELDS = ["CTR", "CR", "eCPC", "eCPA", "ROAS", "ROI"]

def align_groups(ref: pd.DataFrame, act: pd.DataFrame, group_keys: List[str]) -> pd.DataFrame:
    # inner join to compare only matching groups
    ref2 = ref[group_keys + KPI_FIELDS].copy()
    act2 = act[group_keys + KPI_FIELDS].copy()
    merged = ref2.merge(act2, on=group_keys, suffixes=("_ref", "_act"))
    return merged

def compare_kpis(merged: pd.DataFrame, abs_thr: float, rel_thr: float) -> Dict[str, Any]:
    mismatches: List[Dict[str, Any]] = []
    for _, row in merged.iterrows():
        row_fail = False
        diffs = {}
        for k in KPI_FIELDS:
            ref_v = float(row[f"{k}_ref"])
            act_v = float(row[f"{k}_act"])
            abs_diff = abs(act_v - ref_v)
            rel_diff = 0.0 if ref_v == 0 else abs_diff / (abs(ref_v) + 1e-12)
            pass_k = (abs_diff <= abs_thr) or (rel_diff <= rel_thr)
            diffs[k] = {"ref": ref_v, "act": act_v, "abs": abs_diff, "rel": rel_diff, "pass": bool(pass_k)}
            if not pass_k:
                row_fail = True
        if row_fail:
            grp = {k: row[k] for k in merged.columns if k in merged.columns and k not in [f"{m}_ref" for m in KPI_FIELDS] + [f"{m}_act" for m in KPI_FIELDS]}
            mismatches.append({"group": grp, "diffs": diffs})
    ok = len(mismatches) == 0
    return {"pass": ok, "mismatches": mismatches}

def _fmt_pct(x: float) -> str:
    return f"{x*100:.2f}%"

def make_markdown_summary(report: Dict[str, Any]) -> str:
    lines = []
    lines.append("# KPI Verification — QA3")
    lines.append("")
    th = report.get("thresholds", {})
    lines.append(f"- Absolute threshold: {th.get('absolute', 0):.4f} (e.g., 0.005 => 0.5%)")
    lines.append(f"- Relative threshold: {th.get('relative', 0):.4f} (e.g., 0.0200 => 2.00%)")
    lines.append("")
    totals = report.get("totals", {})
    lines.append("## Totals")
    lines.append(f"- Reference rows: {totals.get('ref_rows', 0)}")
    lines.append(f"- Actual rows: {totals.get('act_rows', 0)}")
    lines.append(f"- Groups compared: {totals.get('groups_compared', 0)}")
    lines.append("")
    if report.get("result") == "SKIPPED":
        lines.append("_Skipped: no data._")
        return "\n".join(lines)
    if report.get("pass", False):
        lines.append("✅ **PASS** — all KPIs within thresholds.")
    else:
        lines.append("❌ **FAIL** — KPI mismatches detected.")
        lines.append("")
        lines.append("### Mismatches")
        for m in report.get("mismatches", [])[:50]:
            grp = ", ".join([f"{k}={v}" for k, v in m["group"].items()])
            lines.append(f"- **Group:** {grp}")
            for k, d in m["diffs"].items():
                if not d["pass"]:
                    rel_pct = _fmt_pct(d["rel"])
                    lines.append(f"  - {k}: ref={d['ref']:.6g}, act={d['act']:.6g}, |Δ|={d['abs']:.6g}, rel={rel_pct}")
    lines.append("")
    lines.append("---")
    lines.append("_Generated by qa_metrics_verify.py (QA3)._")
    return "\n".join(lines)
