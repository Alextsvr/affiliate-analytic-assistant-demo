
from __future__ import annotations
import os, json, importlib
from typing import List, Dict, Any
from core.utils.logger import get_logger
log = get_logger("plugins.registry")
def scan_plugins(plugins_dir: str) -> List[Dict[str, Any]]:
    out = []
    if not os.path.isdir(plugins_dir):
        log.info(f"Plugins dir not found: {plugins_dir}")
        return out
    for name in os.listdir(plugins_dir):
        p = os.path.join(plugins_dir, name)
        m = os.path.join(p, "manifest.json")
        if os.path.isdir(p) and os.path.isfile(m):
            try:
                with open(m, "r", encoding="utf-8") as f:
                    man = json.load(f); man["_path"] = p; out.append(man)
            except Exception as e:
                log.error(f"Failed to read manifest for {name}: {e}")
    return out
def load_provider(manifest: Dict[str, Any]):
    entry = manifest.get("entry")
    try:
        if ":" in entry:
            module_name, class_name = entry.split(":")
        else:
            module_name, class_name = entry.rsplit(".", 1)
        mod = importlib.import_module(module_name)
        cls = getattr(mod, class_name); return cls()
    except Exception as e:
        log.error(f"Import error for plugin '{manifest.get('name')}' entry '{entry}': {e}")
        return None
def build_registry(selected_manifests: List[Dict[str, Any]], plugins_config: Dict[str, Any]):
    reg = {}
    for m in selected_manifests:
        name = m.get("name")
        cfg = (plugins_config or {}).get(name, {})
        if not cfg or not cfg.get("enabled", False):
            continue
        inst = load_provider(m)
        if inst is None: continue
        reg[name] = {"manifest": m, "instance": inst, "config": cfg.get("config", {})}
    return reg
