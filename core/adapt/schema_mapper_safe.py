from __future__ import annotations
from typing import Any, Dict
import pandas as pd

def _is_int_like(x: Any) -> bool:
    try:
        if pd.isna(x): return False
        if isinstance(x, bool): return False
        if isinstance(x, int): return True
        if isinstance(x, float): return float(x).is_integer()
        s = str(x).strip()
        if s == '': return False
        return float(s).is_integer()
    except Exception:
        return False

def _value_stats_safe(col) -> Dict[str, float]:
    s = pd.Series(col)
    s2 = s.dropna()
    result = {"n": float(len(s)), "n_nan": float(len(s) - len(s2)), "frac_int": 0.0, "n_unique": float(int(s2.nunique()))}
    if len(s2) > 0:
        result["frac_int"] = float(pd.Series(s2).map(_is_int_like).mean())
    return result

try:
    import core.adapt.schema_mapper as schema_mapper  # type: ignore
    schema_mapper._value_stats = _value_stats_safe
except Exception:
    pass
