from typing import Any
import pandas as pd

def is_int_like(x: Any) -> bool:
    try:
        if pd.isna(x): 
            return False
        if isinstance(x, bool):
            return False
        if isinstance(x, int):
            return True
        if isinstance(x, float):
            return float(x).is_integer()
        sx = str(x).strip()
        if sx == "":
            return False
        fx = float(sx)
        return fx.is_integer()
    except Exception:
        return False

def frac_integers(series: pd.Series) -> float:
    if series is None or len(series) == 0:
        return 0.0
    s2 = pd.Series(series).dropna()
    if len(s2) == 0:
        return 0.0
    return float(s2.map(is_int_like).mean())

try:
    import core.adapt.schema_mapper as schema_mapper  # type: ignore
    if hasattr(schema_mapper, "_value_stats"):
        orig = schema_mapper._value_stats
        def _value_stats_safe(col):
            stats = orig(col)
            try:
                stats["frac_int"] = frac_integers(col)
            except Exception:
                stats["frac_int"] = 0.0
            return stats
        schema_mapper._value_stats = _value_stats_safe
except Exception:
    pass
