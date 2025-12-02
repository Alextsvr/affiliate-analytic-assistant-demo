# SPDX-License-Identifier: MIT
from __future__ import annotations
import pandas as pd
import yaml

def _load_cfg(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def _map_val(val: str, mapping: dict) -> str | None:
    if not isinstance(val, str) or not val.strip():
        return None
    key = val.strip().lower()
    return mapping.get(key)

def enrich(df: pd.DataFrame, config_path: str = "configs/utm_categories.yaml") -> pd.DataFrame:
    """Categorize traffic based on UTM parameters.


    Adds columns:

      - utm_source_cat

      - utm_medium_cat

      - utm_campaign_cat

    """

    if df is None or df.empty:
        return df

    cfg = _load_cfg(config_path)

    sources_map = cfg.get("sources", {})

    mediums_map = cfg.get("mediums", {})

    campaigns_map = cfg.get("campaigns", {})

    out = df.copy()

    if "utm_source" in out.columns:
        out["utm_source_cat"] = out["utm_source"].map(lambda x: _map_val(x, sources_map))

    if "utm_medium" in out.columns:
        out["utm_medium_cat"] = out["utm_medium"].map(lambda x: _map_val(x, mediums_map))

    if "utm_campaign" in out.columns:
        out["utm_campaign_cat"] = out["utm_campaign"].map(lambda x: _map_val(x, campaigns_map))

    return out

