# -*- coding: utf-8 -*-
"""
Write `last_snapshot.json` **inside** a given snapshot directory.

The file contains:
- version (suffix trimmed)
- timestamp (UTC, ISO8601 with offset)
- hashes per section (core/modules/configs/dashboard/plugins_ext/data) computed INSIDE the snapshot
- discovered modules (from modules/**/module_config.json and plugins_ext/**/manifest.json)
- changes_since_last (diff of _files vs previous snapshot's last_snapshot.json, if provided)
- _files: list of ALL files inside the snapshot (excluding nothing except top-level dist/build/.git if they ever appear)

Usage (programmatic):
    write_last_snapshot_json(snap_dir, prev_snap_dir=None) -> Path
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib

SECTIONS = ["core", "modules", "configs", "dashboard", "plugins_ext", "data"]

def _norm(base: Path, p: Path) -> str:
    return str(p.relative_to(base).as_posix())

def _iter_all_files(base: Path) -> list[Path]:
    files: list[Path] = []
    for p in base.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(base)
        # within snapshot there is no 'snapshots' dir; keep __pycache__/pyc to match legacy
        if rel.parts and rel.parts[0] in {".git"}:
            continue
        files.append(p)
    files.sort(key=lambda x: _norm(base, x))
    return files

def _hash_section(base: Path, section_dir: Path) -> str:
    h = hashlib.sha256()
    if not section_dir.exists():
        return h.hexdigest()
    for p in section_dir.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(base)
        h.update(str(rel).encode("utf-8", errors="ignore"))
        try:
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1024*1024), b""):
                    h.update(chunk)
        except Exception:
            continue
    return h.hexdigest()

def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def _scan_modules(base: Path) -> list[dict]:
    out: list[dict] = []
    # standard modules
    mods_root = base / "modules"
    if mods_root.exists():
        for cfg in mods_root.rglob("module_config.json"):
            data = _read_json(cfg) or {}
            name = data.get("name") or cfg.parent.name
            cat = (data.get("category") or cfg.parent.parent.name).lower()
            ver = data.get("version") or "0.0.0"
            out.append({"name": name, "category": cat, "version": ver, "path": _norm(base, cfg.parent)})
    # plugins_ext root + sub-manifests
    pext = base / "plugins_ext"
    if pext.exists():
        if (pext / "module_config.json").exists():
            data = _read_json(pext / "module_config.json") or {}
            out.append({
                "name": data.get("name") or pext.name,
                "category": (data.get("category") or "ingest").lower(),
                "version": data.get("version") or "0.0.0",
                "path": _norm(base, pext)
            })
        for man in pext.rglob("manifest.json"):
            data = _read_json(man) or {}
            nm = data.get("name") or man.parent.name
            cat = (data.get("category") or data.get("type") or "ingest").lower()
            ver = data.get("version") or "0.0.0"
            out.append({"name": nm, "category": cat, "version": ver, "path": _norm(base, man.parent)})
    # de-dup
    uniq = {}
    for d in out:
        uniq[(d["name"], d["path"])] = d
    return sorted(uniq.values(), key=lambda x: (x["category"], x["name"]))

def _strip_suffix(version: str) -> str:
    return version.split("-", 1)[0].strip()

def _get_version(base: Path) -> str:
    # Try snapshot's core/version.py via reading latest.json copied inside snapshot
    latest = base / "latest.json"
    if latest.exists():
        try:
            data = _read_json(latest) or {}
            if data.get("version"):
                return _strip_suffix(str(data["version"]))
        except Exception:
            pass
    # Fallback: parse core/version.py within snapshot
    verfile = base / "core" / "version.py"
    if verfile.exists():
        try:
            for line in verfile.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "__version__" in line and "=" in line:
                    v = line.split("=",1)[1].strip().strip('"\'' )
                    return _strip_suffix(v)
        except Exception:
            pass
    return "0.0.0"

def build_payload_for_snapshot(base: Path, prev_last_json: dict | None) -> dict:
    version = _get_version(base)
    ts = datetime.now(timezone.utc).isoformat()

    files = [_norm(base, p) for p in _iter_all_files(base)]
    # hashes
    hashes = {}
    for sec in SECTIONS:
        hashes[sec] = _hash_section(base, base / sec)

    modules = _scan_modules(base)

    # diff vs previous snapshot's _files
    prev_files = set(prev_last_json.get("_files") or []) if isinstance(prev_last_json, dict) else set()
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

def write_last_snapshot_json(snap_dir: Path, prev_snapshot_dir: Path | None = None) -> Path:
    prev_json = None
    if prev_snapshot_dir:
        candidate = prev_snapshot_dir / "last_snapshot.json"
        if candidate.exists():
            prev_json = _read_json(candidate)
    payload = build_payload_for_snapshot(snap_dir, prev_json)
    out = snap_dir / "last_snapshot.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
