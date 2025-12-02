from __future__ import annotations
import json, pandas as pd, numpy as np

def _json_safe(v):
    # Missing values
    if v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)):
        return None
    # Pandas NA/NaT
    if isinstance(v, (type(pd.NA), type(pd.NaT))):
        return None
    # Pandas Timestamp/Timedelta
    if hasattr(v, "isoformat"):
        try:
            return v.isoformat()
        except Exception:
            pass
    # numpy scalar types
    if isinstance(v, (np.generic,)):
        return v.item()
    # Ensure basic types remain
    if isinstance(v, (str, int, float, bool, dict, list)):
        return v
    # Fallback: string
    return str(v)

def to_jsonl_records(df: pd.DataFrame):
    # Convert extension dtypes to Python types
    for c in df.columns:
        if str(df[c].dtype).startswith(("Int", "UInt")):
            df[c] = df[c].astype(object)
    for _, row in df.iterrows():
        rec = {k: _json_safe(v) for k, v in row.items()}
        yield json.dumps(rec, ensure_ascii=False)

def write_jsonl(path: str, df: pd.DataFrame):
    with open(path, "w", encoding="utf-8") as f:
        for line in to_jsonl_records(df):
            f.write(line + "\n")

def read_jsonl(path: str) -> pd.DataFrame:
    recs = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line: continue
            recs.append(json.loads(line))
    return pd.DataFrame(recs)
