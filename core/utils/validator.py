
from __future__ import annotations
import json, re, pandas as pd
from typing import Tuple, Dict, Any
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
def load_schema(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
def validate_df(df: pd.DataFrame, schema: Dict[str, Any]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    required = list(schema["fields"].keys())
    if any(c not in df.columns for c in required):
        bad = df.copy(); bad["__reason"] = "missing_columns"
        return df.head(0), bad
    df = df[required].copy()
    # coerce numeric
    for c in ["interest_index","new_creatives","ctr","cpc","cpm","cr"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    ok = pd.Series(True, index=df.index)
    ok &= df["date"].astype(str).str.match(DATE_RE)
    ok &= df["interest_index"].isna() | (df["interest_index"] >= 0)
    invalid = df.loc[~ok].copy()
    if not invalid.empty:
        invalid["__reason"] = "validation_failed"
    valid = df.loc[ok].copy()
    pk = schema.get("primary_key", ["source","geo","topic","date"])
    before = len(valid); valid = valid.drop_duplicates(subset=pk, keep="last")
    valid.attrs["dedup_removed"] = before - len(valid)
    return valid, invalid
