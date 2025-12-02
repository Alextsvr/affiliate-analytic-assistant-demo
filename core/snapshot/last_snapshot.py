# -*- coding: utf-8 -*-
"""
Generate project-level `last_snapshot.json` with a rich schema.

Schema (example):
{
  "version": "0.2.8.1",
  "timestamp": "2025-08-14T14:52:44.955004+00:00",
  "hashes": { "core": "...", "modules": "...", "configs": "...", "dashboard": "...", "plugins_ext": "...", "data": "..." },
  "modules": [{ "name": "...", "category": "...", "version": "...", "path": "..." }, ...],
  "changes_since_last": { "added": [...], "removed": [...] },
  "_files": ["path/one", ...]
}
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib

ROOT = Path(__file__).resolve().parents[2]

SECTIONS = {
    "core": ROOT / "core",
    "modules": ROOT / "modules",
    "configs": ROOT / "configs",
    "dashboard": ROOT / "dashboard",
    "plugins_ext": ROOT / "plugins_ext",
    "data": ROOT / "data",
}

EXCLUDE_TOP = {".git", "snapshots", "dist", "build"}
# For file list we intentionally include __pycache__ and .pyc to match previous behavior
# but still exclude the above top-level directories.

def _norm(p: Path) -> str:
    return str(p.relative_to(ROOT).as_posix())

def _iter_all_files() -> list[Path]:
    files: list[Path] = []
    for p in ROOT.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(ROOT)
        if rel.parts and rel.parts[0] in EXCLUDE_TOP:
            continue
        files.append(p)
    files.sort(key=lambda x: _norm(x))
    return files

def _hash_section(dir_path: Path) -> str:
    h = hashlib.sha256()
    if not dir_path.exists():
        return h.hexdigest()
    for p in dir_path.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(ROOT)
        if rel.parts and rel.parts[0] in EXCLUDE_TOP:
            continue
        # include file path marker + content in hash
        h.update(str(rel).encode("utf-8", errors="ignore"))
        try:
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1024*1024), b""):
                    h.update(chunk)
        except Exception:
            # skip unreadable files but keep path marker
            continue
    return h.hexdigest()

def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def _scan_modules() -> list[dict]:
    out: list[dict] = []
    # Standard modules: modules/<category>/<name>/module_config.json
    base = SECTIONS.get("modules")
    if base and base.exists():
        for cfg in base.rglob("module_config.json"):
            try:
                data = _read_json(cfg) or {}
                name = data.get("name") or cfg.parent.name
                cat = (data.get("category") or cfg.parent.parent.name).lower()
                ver = data.get("version") or "0.0.0"
                path = _norm(cfg.parent)
                out.append({"name": name, "category": cat, "version": ver, "path": path})
            except Exception:
                continue
    # plugins_ext root module_config.json (optional)
    pext = SECTIONS.get("plugins_ext")
    if pext and (pext / "module_config.json").exists():
        try:
            data = _read_json(pext / "module_config.json") or {}
            out.append({
                "name": data.get("name") or pext.name,
                "category": (data.get("category") or "ingest").lower(),
                "version": data.get("version") or "0.0.0",
                "path": _norm(pext)
            })
        except Exception:
            pass
    # plugins_ext sub-manifests (manifest.json)
    if pext and pext.exists():
        for m in pext.rglob("manifest.json"):
            try:
                data = _read_json(m) or {}
                nm = data.get("name") or m.parent.name
                cat = (data.get("category") or data.get("type") or "ingest").lower()
                ver = data.get("version") or "0.0.0"
                out.append({"name": nm, "category": cat, "version": ver, "path": _norm(m.parent)})
            except Exception:
                continue
    # de-dup by (name,path)
    uniq = {}
    for d in out:
        uniq[(d["name"], d["path"])] = d
    return sorted(uniq.values(), key=lambda x: (x["category"], x["name"]))

def _strip_suffix(version: str) -> str:
    # "0.2.8.1-alpha-final" -> "0.2.8.1"
    return version.split("-", 1)[0].strip()

def build_payload(version_info: dict) -> dict:
    version = _strip_suffix(str(version_info.get("version","0.0.0")))
    ts = datetime.now(timezone.utc).isoformat()
    files = [_norm(p) for p in _iter_all_files()]
    # hashes per section
    hashes = {k: _hash_section(p) for k, p in SECTIONS.items()}
    modules = _scan_modules()
    # diff vs previous last_snapshot.json
    prev_path = ROOT / "last_snapshot.json"
    added, removed = [], []
    if prev_path.exists():
        prev = _read_json(prev_path) or {}
        prev_files = set(prev.get("_files") or [])
        cur_files = set(files)
        added = sorted(list(cur_files - prev_files))
        removed = sorted(list(prev_files - cur_files))
    payload = {
        "version": version,
        "timestamp": ts,
        "hashes": hashes,
        "modules": modules,
        "changes_since_last": {"added": added, "removed": removed},
        "_files": files,
    }
    return payload

def write_last_snapshot_json() -> Path:
    # Avoid importing heavy codepaths; read version via latest.json if present
    try:
        from core.version import get_version_info  # type: ignore
        vinfo = get_version_info()
    except Exception:
        # fallback to file
        vinfo = {}
        try:
            latest = json.loads((ROOT / "latest.json").read_text(encoding="utf-8"))
            vinfo["version"] = latest.get("version","0.0.0")
        except Exception:
            vinfo["version"] = "0.0.0"
    payload = build_payload(vinfo)
    out = ROOT / "last_snapshot.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
