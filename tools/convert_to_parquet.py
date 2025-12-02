#!/usr/bin/env python3
"""
Convert CSV dataset to partitioned Parquet by date and source.
Compatibility patch: supports `config/data.toml` OR `configs/data.toml`,
plus env overrides AAA_RAW_CSV and AAA_PARQUET_OUT.
"""
import os
from pathlib import Path
import pandas as pd

# Python 3.11: tomllib is stdlib; fallback to tomli if needed
try:
    import tomllib as toml
except Exception:  # pragma: no cover
    toml = None

REQUIRED = [
    "date","source","campaign","adset","creative_id","geo","device",
    "impressions","clicks","spend","conversions","revenue"
]

def _load_toml(p: Path):
    if not p.exists():
        return {}
    if toml is None:
        raise RuntimeError(f"{p} found but tomllib/tomli not available")
    with p.open("rb") as f:
        raw = toml.load(f)
    return raw.get("paths", {})

def load_config():
    # env overrides first
    raw_csv_env = os.getenv("AAA_RAW_CSV")
    out_dir_env = os.getenv("AAA_PARQUET_OUT")
    # search order: config/data.toml -> configs/data.toml -> defaults
    paths_cfg = {}
    for candidate in [Path("config/data.toml"), Path("configs/data.toml")]:
        if candidate.exists():
            paths_cfg = _load_toml(candidate)
            print(f"[convert] using config: {candidate}")
            break
    raw_csv = raw_csv_env or paths_cfg.get("raw_csv", "data/raw/data.csv")
    out_dir = out_dir_env or paths_cfg.get("out_dir", "data/parquet")
    return {"raw_csv": raw_csv, "out_dir": out_dir}

def enforce_schema(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    # normalize date to ISO (yyyy-mm-dd) as string
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date.astype("string")
    # numeric coercion
    for col in ["impressions","clicks","spend","conversions","revenue"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    # fill
    for col in ["impressions","clicks","conversions"]:
        df[col] = df[col].fillna(0).astype("int64")
    for col in ["spend","revenue"]:
        df[col] = df[col].fillna(0.0).astype("float64")
    # strings
    for col in ["source","campaign","adset","creative_id","geo","device"]:
        df[col] = df[col].astype("string")
    return df

def main():
    cfg = load_config()
    raw_csv = Path(cfg["raw_csv"])
    out_dir = Path(cfg["out_dir"])
    if not raw_csv.exists():
        raise FileNotFoundError(f"Input CSV not found: {raw_csv}. "
                                "Set AAA_RAW_CSV env or edit config/data.toml or configs/data.toml")
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[convert] reading: {raw_csv}")
    df = pd.read_csv(raw_csv)
    df = enforce_schema(df)
    print(f"[convert] writing partitioned parquet to: {out_dir}")
    df.to_parquet(out_dir, partition_cols=["date","source"], engine="pyarrow", index=False)
    print("[convert] done.")

if __name__ == "__main__":
    main()
