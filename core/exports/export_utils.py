# SPDX-License-Identifier: MIT
from __future__ import annotations
import os, json
from datetime import datetime
import pandas as pd

def _ensure_dir(dirpath: str):
    os.makedirs(dirpath, exist_ok=True)

# ---------- Anomalies ----------
def export_anomalies(df: pd.DataFrame, fmt: str = "csv") -> str:
    export_dir = os.path.join("exports", "anomalies")
    _ensure_dir(export_dir)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    base = os.path.join(export_dir, f"anomalies_{ts}")
    fmt = fmt.lower()
    if fmt == "csv":
        path = base + ".csv"
        df.to_csv(path, index=False)
        return path
    if fmt == "xlsx":
        path = base + ".xlsx"
        with pd.ExcelWriter(path, engine="xlsxwriter") as wr:
            df.to_excel(wr, index=False, sheet_name="anomalies")
        return path
    if fmt == "jsonl":
        path = base + ".jsonl"
        with open(path, "w", encoding="utf-8") as f:
            for _, r in df.iterrows():
                rec = r.to_dict()
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return path
    raise ValueError(f"Unsupported format for anomalies: {fmt}")

# ---------- Budget Advisor ----------
def export_budget(df: pd.DataFrame, fmt: str = "csv") -> str:
    export_dir = os.path.join("exports", "budget")
    _ensure_dir(export_dir)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    base = os.path.join(export_dir, f"budget_advisor_{ts}")
    fmt = fmt.lower()
    if fmt == "csv":
        path = base + ".csv"
        df.to_csv(path, index=False)
        return path
    if fmt == "xlsx":
        path = base + ".xlsx"
        with pd.ExcelWriter(path, engine="xlsxwriter") as wr:
            df.to_excel(wr, index=False, sheet_name="budget")
        return path
    if fmt == "jsonl":
        path = base + ".jsonl"
        with open(path, "w", encoding="utf-8") as f:
            for _, r in df.iterrows():
                f.write(json.dumps(r.to_dict(), ensure_ascii=False) + "\n")
        return path
    raise ValueError(f"Unsupported format for budget: {fmt}")

# ---------- Data Quality ----------
def export_data_quality(report: dict, fmt: str = "xlsx") -> str:
    export_dir = os.path.join("exports", "data_quality")
    _ensure_dir(export_dir)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    base = os.path.join(export_dir, f"data_quality_report_{ts}")
    if fmt.lower() == "xlsx":
        path = base + ".xlsx"
        with pd.ExcelWriter(path, engine="xlsxwriter") as wr:
            # Completeness
            comp = report.get("completeness", {})
            pd.DataFrame.from_dict(comp, orient="index", columns=["Completeness"]).to_excel(wr, sheet_name="Completeness")
            # Type issues
            types = report.get("types_issues", {})
            pd.DataFrame.from_dict(types, orient="index", columns=["TypeIssue"]).to_excel(wr, sheet_name="TypeIssues")
            # PK Dupes
            pd.DataFrame({"PK Duplicates Ratio":[report.get("pk_dupes_ratio", 0.0)]}).to_excel(wr, sheet_name="PKDupes")
            # Outliers
            pd.DataFrame({"Outlier Ratio":[report.get("outlier_ratio", 0.0)]}).to_excel(wr, sheet_name="Outliers")
            # Summary
            pd.DataFrame({"DQ Score":[report.get("dq_score", 0.0)], "Status":[report.get("status","")] }).to_excel(wr, sheet_name="Summary")
        return path
    raise ValueError(f"Unsupported format for data_quality: {fmt}")
