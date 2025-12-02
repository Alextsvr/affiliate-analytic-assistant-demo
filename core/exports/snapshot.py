# SPDX-License-Identifier: MIT
from __future__ import annotations
import os, json
from datetime import datetime
import pandas as pd
from core import version

def _ensure_dir(dirpath: str):
    os.makedirs(dirpath, exist_ok=True)

def export_dataset_snapshot(df: pd.DataFrame, export_dir: str = "exports/snapshots") -> str:
    _ensure_dir(export_dir)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    vinfo = version.get_version_info()
    base = os.path.join(export_dir, f"dataset_snapshot_{ts}")
    parquet_path = base + ".parquet"
    df.to_parquet(parquet_path, index=False)
    meta = {
        "version": vinfo,
        "exported_at": ts,
        "rows": int(len(df))
    }
    meta_path = base + "_meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return parquet_path
