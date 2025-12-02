
import re, yaml, os
import pandas as pd

DEFAULT_MAP_PATH = "configs/schema_map.yaml"

def load_synonyms(path: str = DEFAULT_MAP_PATH) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {k: [str(v).lower() for v in (vals or [])] for k, vals in data.items()}

def normalize_name(name: str) -> str:
    return re.sub(r"[^\w]+", "_", str(name).strip().lower()).strip("_")

def match_roles(df: pd.DataFrame, synonyms: dict) -> dict:
    cols = [normalize_name(c) for c in df.columns]
    role_to_col = {}

    def find_by_syn(role):
        syns = [normalize_name(s) for s in synonyms.get(role, [])]
        for c in cols:
            if c in syns:
                return df.columns[cols.index(c)]
        return None

    for role in ["date","source","geo","topic","impressions","clicks","cost","conversions","revenue"]:
        col = find_by_syn(role)
        if col is not None:
            role_to_col[role] = col

    if "date" not in role_to_col:
        for c in df.columns:
            s = df[c]
            if pd.api.types.is_datetime64_any_dtype(s):
                role_to_col["date"] = c; break
            if s.dtype == object and s.astype(str).str.contains(r"[\d./:-]", regex=True).mean() > 0.7:
                role_to_col["date"] = c; break

    if "geo" not in role_to_col:
        for c in df.columns:
            if df[c].nunique(dropna=True) <= max(50, len(df)//10):
                if str(c).lower() in ["country","geo","region","locale"]:
                    role_to_col["geo"] = c; break

    if "source" not in role_to_col:
        for c in df.columns:
            if str(c).lower() in ["source","channel","platform","network","traffic_source"]:
                role_to_col["source"] = c; break

    return role_to_col
