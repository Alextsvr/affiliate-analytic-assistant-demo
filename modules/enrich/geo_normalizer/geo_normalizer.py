# SPDX-License-Identifier: MIT
from __future__ import annotations
import pandas as pd
import yaml

DEFAULT_TIER = 3
DEFAULT_TZ = "UTC"

def _load_geo_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data

def enrich(df: pd.DataFrame, config_path: str = "configs/geo_tiers.yaml") -> pd.DataFrame:
    """Add geo_tier and timezone columns based on ISO-2 GEO codes.


    - Unknown GEO -> tier=3, timezone=UTC

    - GEO is expected to be an ISO-2 uppercase code.

    """

    if df is None or df.empty or "geo" not in df.columns:
        return df

    cfg = _load_geo_config(config_path)

    tiers = cfg.get("tiers", {})

    timezones = cfg.get("timezones", {})

    out = df.copy()

    g = out["geo"].astype(object).fillna("").str.upper()

    out["geo_tier"] = g.map(tiers).fillna(DEFAULT_TIER).astype(int)

    out["timezone"] = g.map(timezones).fillna(DEFAULT_TZ).astype(str)

    return out

