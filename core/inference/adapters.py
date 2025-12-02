from __future__ import annotations
import re
import pandas as pd
from typing import Dict, List, Optional

def _slug(s: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s or "").strip("_")
    return s.lower()

def _find_first(df: pd.DataFrame, patterns: List[str]) -> Optional[str]:
    cols = {c: _slug(c) for c in df.columns}
    for raw, slug in cols.items():
        for p in patterns:
            if re.fullmatch(p, slug):
                return raw
    return None

def _numeric_cols(df: pd.DataFrame) -> List[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]

def detect_schema(df: pd.DataFrame, schema_cfg: Optional[Dict]=None) -> Dict:
    schema_cfg = schema_cfg or {}
    out = {"date": None, "dims": {}, "metrics": {}}
    date_pat = schema_cfg.get("date") or [r"date", r"day", r"(created|event)(_)?(at|date)", r"timestamp"]
    out["date"] = _find_first(df, date_pat)
    out["dims"]["source"] = _find_first(df, schema_cfg.get("source") or [r"source", r"channel", r"traffic(_)?source"])
    out["dims"]["geo"]    = _find_first(df, schema_cfg.get("geo")    or [r"geo", r"country", r"region"])
    out["dims"]["topic"]  = _find_first(df, schema_cfg.get("topic")  or [r"topic", r"campaign", r"ad(_)?set", r"creative"])
    metrics_map = {
        "clicks":      schema_cfg.get("clicks")      or [r"clicks?", r"clk"],
        "impressions": schema_cfg.get("impressions") or [r"impressions?", r"imps?", r"views?"],
        "spend":       schema_cfg.get("spend")       or [r"spend", r"cost", r"ad(_)?cost", r"cac"],
        "revenue":     schema_cfg.get("revenue")     or [r"revenue", r"rev", r"ngr", r"income"],
        "conversions": schema_cfg.get("conversions") or [r"conversions?", r"orders?", r"deposits?"],
        "interest_index": schema_cfg.get("interest_index") or [r"interest(_)?index", r"score", r"trend"],
        "new_creatives": schema_cfg.get("new_creatives") or [r"new(_)?creatives?", r"creatives?(_)?new"]
    }
    for k, pats in metrics_map.items():
        out["metrics"][k] = _find_first(df, pats)
    return out

def _parse_date(s: pd.Series) -> pd.Series:
    dt = pd.to_datetime(s, errors="coerce", dayfirst=True, utc=False)
    return dt.dt.date.astype("string")

def _first_not_none(*vals):
    for v in vals:
        if v is not None:
            return v
    return None

def to_metrics_contract_any(df: pd.DataFrame, schema_cfg: Optional[Dict]=None) -> pd.DataFrame:
    work = df.copy()
    schema = detect_schema(work, schema_cfg)

    date_col = schema["date"]
    if date_col is None:
        for c in work.columns:
            if pd.api.types.is_datetime64_any_dtype(work[c]):
                date_col = c
                break
        if date_col is None:
            work["_tmp_date"] = pd.Timestamp("today").normalize()
            date_col = "_tmp_date"
    work["date"] = _parse_date(work[date_col])

    source = _first_not_none(schema["dims"].get("source"), "source")
    geo    = _first_not_none(schema["dims"].get("geo"), "geo")
    topic  = _first_not_none(schema["dims"].get("topic"), "topic")

    if source not in work.columns:
        work["source"] = "unknown"
    else:
        work["source"] = work[source].astype("string")

    if geo not in work.columns:
        work["geo"] = "NA"
    else:
        work["geo"] = work[geo].astype("string")

    if topic not in work.columns:
        cand = None
        for c in work.columns:
            if c in ["date","source","geo"]:
                continue
            if work[c].nunique(dropna=True) <= 100 and not pd.api.types.is_numeric_dtype(work[c]):
                cand = c; break
        work["topic"] = (work[cand] if cand else "general").astype("string")
    else:
        work["topic"] = work[topic].astype("string")

    clicks      = schema["metrics"].get("clicks")
    impressions = schema["metrics"].get("impressions")
    spend       = schema["metrics"].get("spend")
    revenue     = schema["metrics"].get("revenue")
    conversions = schema["metrics"].get("conversions")
    interest    = schema["metrics"].get("interest_index")
    creatives   = schema["metrics"].get("new_creatives")

    def num(col):
        return pd.to_numeric(work[col], errors="coerce") if col in work.columns else pd.Series([pd.NA]*len(work))

    clicks_s  = num(clicks)
    imps_s    = num(impressions)
    spend_s   = num(spend)
    revenue_s = num(revenue)
    conv_s    = num(conversions)

    if interest and interest in work.columns:
        interest_s = pd.to_numeric(work[interest], errors="coerce")
    else:
        nums = _numeric_cols(work)
        if nums:
            best = max(nums, key=lambda c: work[c].std(skipna=True) or 0)
            interest_s = pd.to_numeric(work[best], errors="coerce")
        else:
            interest_s = pd.Series([pd.NA]*len(work))

    new_creatives_s = pd.to_numeric(work[creatives], errors="coerce") if (creatives and creatives in work.columns) else pd.Series([0]*len(work))

    ctr = clicks_s.divide(imps_s).replace([pd.NA, pd.NaT], pd.NA)
    cpm = spend_s.divide(imps_s).mul(1000)
    cpc = spend_s.divide(clicks_s.replace(0, pd.NA))
    cr  = conv_s.divide(clicks_s.replace(0, pd.NA))

    out = pd.DataFrame({
        "source": work["source"],
        "geo": work["geo"],
        "topic": work["topic"],
        "date": work["date"].astype("string"),
        "interest_index": interest_s,
        "new_creatives": new_creatives_s,
        "ctr": ctr,
        "cpc": cpc,
        "cpm": cpm,
        "cr": cr,
    })
    out = out.dropna(subset=["date"])
    out = out.drop_duplicates(subset=["source","geo","topic","date"], keep="last")
    return out
