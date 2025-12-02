
import re, json, hashlib
from typing import Dict, Tuple, List, Optional
import pandas as pd
from pathlib import Path

REQUIRED_KEYS = ["date","source","campaign","adset","creative_id","geo","device","impressions","clicks","spend","conversions","revenue"]

_ALIASES_CACHE = None

def _load_aliases(project_root: Path) -> dict:
    """Load aliases from configs/schema/aliases.json"""
    global _ALIASES_CACHE
    if _ALIASES_CACHE is not None:
        return _ALIASES_CACHE
    p = project_root / "configs" / "schema" / "aliases.json"
    if not p.exists():
        p = project_root / "configs.schema.aliases.json"
    try:
        _ALIASES_CACHE = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        _ALIASES_CACHE = {}
    return _ALIASES_CACHE

def _norm(name: str) -> str:
    return re.sub(r"\s+", "_", str(name).strip().lower())

def _header_score(col: str, key: str, aliases: dict) -> float:
    coln = _norm(col)
    score = 0.0
    if coln == key: score += 1.0
    for a in aliases.get(key, []):
        an = _norm(a)
        if coln == an: score += 0.95
        elif an in coln: score += 0.6
    if key in coln: score += 0.65
    return min(score, 1.2)

def _value_stats(series: pd.Series) -> dict:
    s = pd.to_numeric(series, errors="coerce")
    s2 = s.dropna()
    frac_int = float((s2.apply(float.is_integer).mean()) if len(s2) else 0.0)
    frac_nonneg = float((s2.ge(0).mean()) if len(s2) else 0.0)
    mean = float(s2.mean()) if len(s2) else 0.0
    nunique = int(series.nunique(dropna=True))
    return dict(frac_int=frac_int, frac_nonneg=frac_nonneg, mean=mean, nunique=nunique)

def _value_score(col: pd.Series, key: str) -> float:
    if key in ("clicks","impressions","conversions"):
        st = _value_stats(col)
        return 0.5*st["frac_int"] + 0.3*st["frac_nonneg"] + 0.2*(1.0 if st["mean"]>=0 else 0.0)
    if key in ("spend","revenue"):
        st = _value_stats(col)
        return 0.4*(1.0 if st["mean"]>=0 else 0.0) + 0.4*st["frac_nonneg"] + 0.2*(1.0 if st["frac_int"]<0.8 else 0.5)
    if key == "date":
        ok = pd.to_datetime(col, errors="coerce", dayfirst=True).notna().mean()
        return 0.8*ok
    return 0.0

def detect_schema(df: pd.DataFrame, project_root: Path) -> Tuple[Dict[str,str], Dict[str,float], List[str]]:
    """Return mapping, confidence, and list of unmapped columns likely important (dimensions)."""
    aliases = _load_aliases(project_root)
    mapping, conf = {}, {}
    cols = list(df.columns)
    for key in REQUIRED_KEYS:
        best_col, best_score = None, 0.0
        for c in cols:
            hs = _header_score(str(c), key, aliases)
            vs = _value_score(df[c], key)
            score = hs*0.7 + vs*0.3
            if score > best_score:
                best_score, best_col = score, c
        if best_col is not None and best_score >= 0.55:
            mapping[key] = best_col
            conf[key] = round(best_score,3)
    mapped_cols = set(mapping.values())
    unmapped = [c for c in cols if c not in mapped_cols]
    return mapping, conf, unmapped

def file_hash(path: Path, head_bytes: int = 20000) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(head_bytes))
    return h.hexdigest()[:16]

def _to_num(s):
    import math
    if pd.isna(s): return 0.0
    if isinstance(s,(int,float)): return float(s)
    x = str(s).replace(" ", "").replace("\u00a0","")
    if x.count(",")>0 and x.count(".")==0: x = x.replace(",", ".")
    x = re.sub(r"[^0-9\.-]", "", x)
    try: 
        v = float(x) if x not in ("",".","-","-.") else 0.0
        if math.isfinite(v): return v
        return 0.0
    except: 
        return 0.0

def apply_mapping(df: pd.DataFrame, mapping: Dict[str,str], keep_extra: bool = False, extra_keep: Optional[List[str]] = None) -> pd.DataFrame:
    """Apply mapping to df. If keep_extra=True, append non-mapped columns (or extra_keep list) as dimensions with 'dim_' prefix."""
    out = pd.DataFrame()
    if "date" in mapping:
        out["date"] = pd.to_datetime(df[mapping["date"]], errors="coerce", dayfirst=True).dt.date
    else:
        out["date"] = pd.NaT
    for dim in ["source","campaign","adset","creative_id","geo","device"]:
        col = mapping.get(dim)
        out[dim] = df[col].astype(str) if col in df.columns else "unknown"
    for met in ["impressions","clicks","conversions"]:
        col = mapping.get(met)
        out[met] = df[col].map(_to_num).clip(lower=0) if col in df.columns else 0.0
    for met in ["spend","revenue"]:
        col = mapping.get(met)
        out[met] = df[col].map(_to_num) if col in df.columns else 0.0
    if keep_extra:
        mapped_cols = set(mapping.values())
        extra_keep = extra_keep or []
        for c in df.columns:
            if c in mapped_cols: 
                continue
            if extra_keep and c not in extra_keep:
                continue
            cname = f"dim_{_norm(c)}"
            out[cname] = df[c]
    return out
