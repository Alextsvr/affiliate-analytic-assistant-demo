# SPDX-License-Identifier: MIT
from __future__ import annotations
import re, hashlib
import pandas as pd
import yaml

def _load_cfg(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def _norm(s: str, norm: dict) -> str:
    if s is None:
        return ""
    t = str(s)
    if norm.get("strip", True):
        t = t.strip()
    if norm.get("lower", True):
        t = t.lower()
    if norm.get("collapse_ws", True):
        t = re.sub(r"\s+", " ", t)
    if norm.get("remove_non_alnum", False):
        t = re.sub(r"[^0-9a-zA-Z]+", "", t)
    return t

def _hash_value(text: str, algo: str = "md5", salt: str = "") -> str:
    payload = (salt or "") + text
    if algo == "sha1":
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()
    if algo == "sha256":
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return hashlib.md5(payload.encode("utf-8")).hexdigest()

def enrich(df: pd.DataFrame, config_path: str = "configs/creative_hash.yaml") -> pd.DataFrame:
    """Add stable creative hash and group (cluster) columns.


    Config options:

      - fields_to_hash: ordered list of columns considered as identity (e.g., creative_id, ad_name)

      - normalize: normalization rules before hashing

      - hash_algo: md5/sha1/sha256

      - output_column: name for hash column

      - group_column: optional alias for cluster id

      - salt: optional salt (keep empty for deterministic across runs)

    """

    if df is None or df.empty:
        return df

    cfg = _load_cfg(config_path)

    fields = cfg.get("fields_to_hash", ["creative_id", "ad_name"]) or []

    norm = cfg.get("normalize", {}) or {}

    algo = cfg.get("hash_algo", "md5")

    salt = cfg.get("salt", "")

    out_col = cfg.get("output_column", "creative_hash")

    grp_col = cfg.get("group_column", "creative_group")


    out = df.copy()


    # Build canonical identity string per row

    def build_identity(row) -> str:
        parts = []
        for f in fields:
            if f in row and pd.notna(row[f]):
                parts.append(_norm(row[f], norm))
        return "|".join([p for p in parts if p])

    # Vectorized apply
    id_series = out.apply(build_identity, axis=1)
    # Fallback to creative_id if identity is empty
    if "creative_id" in out.columns:
        id_series = id_series.mask(id_series.eq(""), out["creative_id"].astype(str).fillna(""))
    # Hash
    out[out_col] = id_series.map(lambda t: _hash_value(t, algo=algo, salt=salt))
    out[grp_col] = out[out_col]
    return out
