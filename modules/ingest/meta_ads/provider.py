# SPDX-License-Identifier: MIT
from __future__ import annotations
import os
from typing import Dict, Any, List, Optional

import numpy as np
import pandas as pd

try:
    import yaml
except Exception:
    yaml = None

# Unified schema v1 (обязательные поля)
REQUIRED = [
    "date", "source", "campaign", "adset", "creative_id", "geo", "device",
    "impressions", "clicks", "spend", "conversions", "revenue"
]

# ------------------------ IO & mapping helpers ------------------------
def _load_schema_map(path: str) -> Dict[str, Any]:
    """Загрузить YAML‑маппинг (может отсутствовать в офлайне)."""
    if yaml is None:
        return {}
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def _read_local(path: str) -> pd.DataFrame:
    """Прочитать локальный файл (CSV / TSV / JSON / JSONL / XLSX)."""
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

def _pick_first(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    for c in candidates:
        if c in df.columns:
            return c
    return None

def _apply_mapping(df: pd.DataFrame, mapping: Dict[str, Any]) -> pd.DataFrame:
    """Спроецировать произвольные столбцы df в unified‑колонки по mapping."""
    out = pd.DataFrame(index=df.index).copy()
    for uni_col, src in mapping.items():
        if isinstance(src, list):
            col = _pick_first(df, src)
            if col is not None:
                out[uni_col] = df[col]
        elif isinstance(src, str):
            if src in df.columns:
                out[uni_col] = df[src]
            else:
                # трактуем как константу (например, source)
                out[uni_col] = src
    return out

# ------------------------ normalization helpers ------------------------
def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """Приведение типов согласно unified schema v1."""
    df = df.copy()

    # Дата → ISO (строка), допускаем на вход timezone‑aware
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True).dt.date.astype("string")

    # Строковые идентификаторы/категории
    for c in ["source", "campaign", "adset", "creative_id", "geo", "device"]:
        if c in df.columns:
            df[c] = df[c].astype("string")

    # Целочисленные метрики
    for c in ["impressions", "clicks", "conversions"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype("Int64")

    # Денежные/вещественные
    for c in ["spend", "revenue"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0).astype(float)

    return df

def _fill_missing_required(df: pd.DataFrame) -> pd.DataFrame:
    """Гарантировать наличие всех REQUIRED с разумными значениями по умолчанию."""
    for c in REQUIRED:
        if c not in df.columns:
            if c in ["impressions", "clicks", "conversions"]:
                df[c] = pd.Series([0] * len(df), dtype="Int64")
            elif c in ["spend", "revenue"]:
                df[c] = 0.0
            else:
                df[c] = pd.NA
    return df[REQUIRED]

# ------------------------ Test‑mode generator ------------------------
def _generate_mock_rows(rows: int = 60, days: int = 14, tz_aware: bool = True) -> pd.DataFrame:
    """Синтетические данные Meta Ads для офлайн‑демо (Test mode)."""
    rng = np.random.default_rng(seed=42)
    end = pd.Timestamp.utcnow().normalize()
    dates = pd.date_range(end=end, periods=max(1, days), freq="D")
    campaigns = np.array(["Spring Sale", "Brand Awareness", "Retargeting", "Scaling GEO"])
    adsets = np.array(["18-24", "25-34", "35-44", "45+"])
    geos = np.array(["US", "DE", "FR", "IN", "BR", "GB"])
    devices = np.array(["ios", "android", "desktop"])

    df = pd.DataFrame({
        "date": rng.choice(dates, size=rows),
        "campaign": rng.choice(campaigns, size=rows),
        "adset": rng.choice(adsets, size=rows),
        "creative_id": rng.integers(100000, 999999, size=rows).astype(str),
        "geo": rng.choice(geos, size=rows),
        "device": rng.choice(devices, size=rows),
        "impressions": rng.integers(100, 20000, size=rows),
        "clicks": rng.integers(10, 1500, size=rows),
        "spend": rng.uniform(5, 400, size=rows).round(2),
        "conversions": rng.integers(0, 120, size=rows),
    })

    # revenue как spend * r + шум; допускаем нули
    rev_ratio = rng.uniform(0.4, 2.0, size=rows)
    df["revenue"] = (df["spend"] * rev_ratio + rng.normal(0, 10, size=rows)).clip(min=0).round(2)

    # источник
    df["source"] = "meta_ads_mock"

    # привести дату к tz‑aware если нужно
    if tz_aware:
        df["date"] = pd.to_datetime(df["date"], utc=True)

    return df

# ------------------------ public API ------------------------
def ingest(
    path: Optional[str] = None,
    schema_map_path: str = "configs/schema_map.yaml",
    mode: str = "Test",
    **kwargs
) -> pd.DataFrame:
    """
    Ingest Meta Ads (mock) → unified schema v1.

    Parameters
    ----------
    path : str | None
        Путь к локальному файлу (CSV/TSV/JSON/JSONL/XLSX). В Test‑режиме может быть None.
    schema_map_path : str
        YAML с правилами маппинга (если нет — используем встроенный fallback).
    mode : {"Test", "Prod"}
        В "Test" без path генерируется синтетический датасет; в "Prod" path обязателен.

    Returns
    -------
    pd.DataFrame
        Датафрейм в unified schema v1 с обязательными полями.
    """
    mode_norm = (mode or "Test").strip().lower()

    # 1) Источник данных: Test → синтетика при отсутствии path; Prod → только файл
    if mode_norm == "test" and not path:
        raw = _generate_mock_rows(
            rows=int(kwargs.get("rows", 80)),
            days=int(kwargs.get("days", 14)),
            tz_aware=True,
        )
    else:
        if not path:
            raise ValueError("`path` is required in Prod mode (and optional in Test mode).")
        raw = _read_local(path)

    # 2) Маппинг к unified schema
    schema_map = _load_schema_map(schema_map_path)
    mapping = (schema_map.get("sources", {}).get("meta_ads_mock", {}) if schema_map else {})

    if not mapping:
        # минимальный fallback‑маппинг
        mapping = {
            "date": ["date", "reporting_date", "day"],
            "source": "meta_ads",
            "campaign": ["campaign", "campaign_name"],
            "adset": ["adset", "adset_name"],
            "creative_id": ["ad_id", "creative_id"],
            "geo": ["country", "geo"],
            "device": ["device", "platform"],
            "impressions": ["impressions", "impr"],
            "clicks": ["clicks"],
            "spend": ["spend", "cost"],
            "conversions": ["conversions", "purchases"],
            "revenue": ["revenue", "purchase_value"],
        }

    uni = _apply_mapping(raw, mapping)

    # 3) Приведение типов и заполнение обязательных полей
    uni = _coerce_types(uni)
    uni = _fill_missing_required(uni)

    # 4) Лёгкая нормализация значений
    if "geo" in uni.columns:
        uni["geo"] = uni["geo"].astype("string").str.upper()

    if "device" in uni.columns:
        uni["device"] = uni["device"].astype("string").str.lower().fillna("unknown")

    if "source" in uni.columns:
        # если source пуст — поставить разумный дефолт
        uni["source"] = uni["source"].fillna("meta_ads")

    return uni
