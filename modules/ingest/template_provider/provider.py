"""Template Provider Module for AAA Ingest Layer.

This is an example ingest module that can be adapted to any new data source.
Fill in the placeholders with actual logic for your provider.
"""
from __future__ import annotations
import os
import pandas as pd
import requests
from typing import Optional, Dict, Any, List

REQUIRED = ["date","source","campaign","adset","creative_id","geo","device",
            "impressions","clicks","spend","conversions","revenue"]

def _read_local(path: str) -> pd.DataFrame:
    """Read local file into DataFrame."""
    ext = os.path.splitext(path)[1].lower()
    if ext in [".csv", ".tsv"]:
        sep = "," if ext == ".csv" else "\t"
        return pd.read_csv(path, sep=sep)
    if ext in [".jsonl", ".ndjson"]:
        return pd.read_json(path, lines=True)
    if ext == ".json":
        return pd.read_json(path)
    if ext in [".xlsx", ".xls"]:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported file extension: {ext}")

def _read_api(endpoint: str, api_key: Optional[str] = None, params: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    """Fetch data from API endpoint. This is a stub — implement for real provider."""
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    resp = requests.get(endpoint, headers=headers, params=params or {})
    resp.raise_for_status()
    data = resp.json()
    return pd.DataFrame(data)

def _normalize(df: pd.DataFrame, mapping: Dict[str, List[str]]) -> pd.DataFrame:
    """Apply mapping to convert raw columns to unified schema v1."""
    out = pd.DataFrame(index=df.index)
    for uni_col, candidates in mapping.items():
        if isinstance(candidates, list):
            for c in candidates:
                if c in df.columns:
                    out[uni_col] = df[c]
                    break
        elif isinstance(candidates, str):
            if candidates in df.columns:
                out[uni_col] = df[candidates]
            else:
                out[uni_col] = candidates
    # Coerce basic types
    out["date"] = pd.to_datetime(out["date"], errors="coerce", utc=True).dt.date.astype("string")
    for c in ["source","campaign","adset","creative_id","geo","device"]:
        if c in out.columns:
            out[c] = out[c].astype("string")
    for c in ["impressions","clicks","conversions"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0).astype("Int64")
    for c in ["spend","revenue"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0).astype(float)
    # Ensure all required columns exist
    for c in REQUIRED:
        if c not in out.columns:
            if c in ["impressions","clicks","conversions"]:
                out[c] = pd.Series([0]*len(out), dtype="Int64")
            elif c in ["spend","revenue"]:
                out[c] = 0.0
            else:
                out[c] = pd.NA
    return out[REQUIRED]

def ingest(source: str, mode: str = "local", mapping: Optional[Dict[str, List[str]]] = None,
           api_key: Optional[str] = None, **kwargs) -> pd.DataFrame:
    """Ingest data from local file or API into unified schema v1."""
    if mode == "local":
        raw = _read_local(source)
    elif mode == "api":
        raw = _read_api(source, api_key=api_key, params=kwargs.get("params"))
    else:
        raise ValueError("mode must be 'local' or 'api'")
    mapping = mapping or {
        "date": ["date"],
        "source": "template_source",
        "campaign": ["campaign"],
        "adset": ["adset"],
        "creative_id": ["creative_id"],
        "geo": ["geo"],
        "device": ["device"],
        "impressions": ["impressions"],
        "clicks": ["clicks"],
        "spend": ["spend"],
        "conversions": ["conversions"],
        "revenue": ["revenue"]
    }
    df = _normalize(raw, mapping)
    return df
