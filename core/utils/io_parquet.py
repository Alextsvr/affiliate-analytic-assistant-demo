
from __future__ import annotations
import pandas as pd
import pathlib

def write_parquet(path: str | pathlib.Path, df: pd.DataFrame) -> str:
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Use pyarrow if available; otherwise pandas will fallback to fastparquet if installed
    df.to_parquet(p, index=False)
    return str(p)

def read_parquet_if_exists(path: str | pathlib.Path) -> pd.DataFrame | None:
    p = pathlib.Path(path)
    if not p.exists():
        return None
    try:
        return pd.read_parquet(p)
    except Exception:
        return None
