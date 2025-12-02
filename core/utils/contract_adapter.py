# core/utils/contract_adapter.py
from __future__ import annotations
import re
from datetime import date as _d
import pandas as pd

CONTRACT = ["source","geo","topic","date","interest_index","new_creatives","ctr","cpc","cpm","cr"]
RE_DATE = re.compile(r"(date|signup|created|report|day)", re.I)

def coerce_to_contract(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=CONTRACT)

    # normalize column names
    df = df.rename(columns={c: str(c).strip().lower() for c in df.columns})

    # locate date column
    date_col = None
    for c in df.columns:
        if RE_DATE.search(str(c)):
            date_col = c
            break
    if date_col is None:
        df["date"] = _d.today().isoformat()
    else:
        d = pd.to_datetime(df[date_col], errors="coerce").dt.date.astype(str)
        df = df.assign(date=d)

    # defaults for categorical fields
    if "source" not in df.columns: df["source"] = "uploaded_csv"
    if "geo"    not in df.columns: df["geo"] = "NA"
    if "topic"  not in df.columns: df["topic"] = "default"

    # numeric metrics (float, NaN allowed; interest_index >= 0)
    for m in ["interest_index","new_creatives","ctr","cpc","cpm","cr"]:
        if m not in df.columns:
            df[m] = float("nan")
        else:
            df[m] = pd.to_numeric(df[m], errors="coerce")

    df["interest_index"] = df["interest_index"].fillna(0.0).clip(lower=0)

    # keep only contract columns (order preserved)
    out = pd.DataFrame({c: df[c] if c in df.columns else float("nan") for c in CONTRACT})
    return out
