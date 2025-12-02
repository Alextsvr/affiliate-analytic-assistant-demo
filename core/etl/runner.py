from __future__ import annotations
import os, yaml, pandas as pd
from datetime import datetime
from core.utils.logger import get_logger
from core.utils.jsonl_io import write_jsonl
from core.etl.normalize import normalize
from core.etl.marts import build_marts
from core.plugins.runtime_registry import scan_plugins, build_registry
from core.inference.adapters import to_metrics_contract_any

log = get_logger("etl.runner")

def _read_core_cfg(path: str = "configs/core.yaml"):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def _read_plugins_cfg(path: str = "configs/plugins.yaml"):
    if not os.path.isfile(path):
        return {"plugins": {}}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {"plugins": {}}

def ingest_demo(core_cfg):
    path = os.path.join(core_cfg.get("data_dir","data"), "demo", "demo_source.csv")
    return pd.read_csv(path)

def ingest_real(core_cfg):
    pdir = core_cfg.get("plugins_dir","plugins_ext")
    manifests = scan_plugins(pdir)
    pcfg = _read_plugins_cfg().get("plugins", {})
    registry = build_registry(manifests, pcfg)
    frames = []
    for name, item in registry.items():
        prov = item["instance"]; cfg = item.get("config", {})
        try:
            df = prov.fetch(core_cfg, cfg)
            if "source" not in df.columns:
                df["source"] = name
            frames.append(df)
            log.info(f"Fetched from plugin {name}: {len(df)} rows")
        except Exception as e:
            log.error(f"Provider '{name}' fetch error: {e}")
    if frames:
        return pd.concat(frames, ignore_index=True)
    cols = ["source","geo","topic","date","interest_index","new_creatives","ctr","cpc","cpm","cr"]
    return pd.DataFrame(columns=cols)

def _load_schema_cfg(path: str = "configs/schema_map.yaml"):
    if os.path.isfile(path):
        try:
            import yaml
            with open(path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}
    return {}

def run_etl(config_path: str = "configs/core.yaml", file_override: str | None = None):
    core_cfg = _read_core_cfg(config_path)
    data_dir = core_cfg.get("data_dir","data")
    os.makedirs(os.path.join(data_dir,"raw"), exist_ok=True)
    os.makedirs(os.path.join(data_dir,"staging"), exist_ok=True)
    os.makedirs(os.path.join(data_dir,"marts"), exist_ok=True)

    prefix = ""
    schema_cfg = _load_schema_cfg()

    if file_override:
        file_override = os.path.abspath(file_override)
        try:
            raw_df = pd.read_csv(file_override)
        except Exception:
            raw_df = pd.read_excel(file_override, engine="openpyxl")
        raw_df = to_metrics_contract_any(raw_df, schema_cfg)
        raw_name = f"raw_upload_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.jsonl"
        prefix = "upload"
    else:
        mode = core_cfg.get("mode","demo")
        raw_df_src = ingest_demo(core_cfg) if mode=="demo" else ingest_real(core_cfg)
        raw_df = to_metrics_contract_any(raw_df_src, schema_cfg)
        raw_name = f"raw_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.jsonl"

    raw_path = os.path.join(data_dir, "raw", raw_name)
    write_jsonl(raw_path, raw_df)
    log.info(f"RAW written: {raw_path} rows={len(raw_df)}")

    valid, invalid = normalize(raw_df, "core/contracts/metrics_schema.json")
    if not invalid.empty:
        from core.utils.jsonl_io import write_jsonl as _wj
        _wj(os.path.join(data_dir,"staging","invalid.jsonl"), invalid)
        log.info(f"Invalid rows: {len(invalid)}")

    staging_path = os.path.join(data_dir, "staging", "valid.jsonl")
    write_jsonl(staging_path, valid)
    log.info(f"Valid rows: {len(valid)} (dedup removed={valid.attrs.get('dedup_removed',0)}) -> {staging_path}")

    if not valid.empty:
        build_marts(valid, data_dir=data_dir, prefix=prefix)
        log.info("Marts built.")
    else:
        log.info("No valid data.")

    return {"raw": len(raw_df), "valid": len(valid), "invalid": len(invalid), "prefix": prefix}
