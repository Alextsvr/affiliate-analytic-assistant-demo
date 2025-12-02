# -*- coding: utf-8 -*-
"""
Snapshot pipeline — updated to save last_snapshot.json inside snapshot dir.
"""
from __future__ import annotations
import argparse, shutil, json, hashlib, re
from pathlib import Path
from datetime import datetime

try:
    from core.version import get_version_info
except Exception:  # fallback
    def get_version_info():
        return {"version": "0.0.0", "channel": "dev", "timestamp": datetime.utcnow().isoformat(timespec="seconds"), "display": "dev 0.0.0"}

try:
    from core.snapshot.diff import write_latest_diff
except Exception:
    write_latest_diff = None  # type: ignore

from core.snapshot.last_snapshot import write_last_snapshot_json  # NEW

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = ROOT / "snapshots"
SNAPSHOTS.mkdir(exist_ok=True, parents=True)

IGNORE_EXT = {".pyc", ".pyo"}
IGNORE_DIRS = {".git", "__pycache__", "snapshots"}

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def should_ignore(path: Path, light: bool) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in IGNORE_DIRS for part in rel.parts):
        return True
    if path.suffix.lower() in IGNORE_EXT:
        return True
    if light and len(rel.parts) >= 2 and rel.parts[0] == "data" and rel.parts[1] == "raw":
        return True
    return False

def _list_snapshots() -> list[Path]:
    if not SNAPSHOTS.exists():
        return []
    items = [p for p in SNAPSHOTS.iterdir() if p.is_dir() and (p / "manifest.json").exists()]
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return items

def _parse_diff_summary() -> dict:
    diff_path = SNAPSHOTS / "diff_LAST.txt"
    result = {"added": 0, "removed": 0, "changed": 0, "added_files": [], "removed_files": [], "changed_files": []}
    if not diff_path.exists():
        return result
    try:
        text = diff_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"Summary:\s*added=(\d+),\s*removed=(\d+),\s*changed=(\d+)", text)
        if m:
            result["added"] = int(m.group(1))
            result["removed"] = int(m.group(2))
            result["changed"] = int(m.group(3))
        section = None
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("## "):
                header = line[3:].strip().lower()
                section = {"added":"added_files","removed":"removed_files","changed":"changed_files"}.get(header.split()[0])
                continue
            if not section:
                continue
            if line.startswith(("+ ", "- ", "* ")):
                item = line[2:].strip()
                if len(result[section]) < 200:
                    result[section].append(item)
    except Exception:
        pass
    return result

def write_latest_json(snap_dir: Path, manifest: dict | None = None) -> Path:
    vinfo = get_version_info()
    latest = {
        "version": vinfo.get("version"),
        "channel": vinfo.get("channel"),
        "timestamp": vinfo.get("timestamp"),
        "display": vinfo.get("display"),
        "snapshot": snap_dir.name,
        "manifest": f"{snap_dir.name}/manifest.json",
        "last_snapshot": f"{snap_dir.name}/last_snapshot.json",  # NEW pointer
        "light": bool(manifest.get("light") if isinstance(manifest, dict) else None),
        "changes": {
            "diff": _parse_diff_summary(),
            "notes": _read_patch_notes(),
        }
    }
    out = SNAPSHOTS / "latest.json"
    out.write_text(json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8")
    return out

def _read_patch_notes(max_chars: int = 4000) -> str | None:
    p = ROOT / "dashboard" / "APP_PATCH_NOTES.txt"
    if not p.exists():
        return None
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
        if len(text) > max_chars:
            text = text[:max_chars].rstrip() + "\n..."
        return text
    except Exception:
        return None

def make_snapshot(light: bool = False) -> Path:
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    snap_dir = SNAPSHOTS / f"snapshot_{ts}"
    snap_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "timestamp": ts,
        "light": light,
        "files": []
    }

    for path in ROOT.rglob("*"):
        if path.is_dir():
            continue
        if should_ignore(path, light):
            continue
        rel = path.relative_to(ROOT)
        target = snap_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        manifest["files"].append({
            "path": str(rel).replace("\\", "/"),
            "sha256": sha256_file(path)
        })

    (snap_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Diff report
    if write_latest_diff is not None:
        try:
            write_latest_diff()
        except Exception:
            pass

    # NEW: write last_snapshot.json inside the new snapshot
    snaps = _list_snapshots()
    prev_snap = snaps[1] if len(snaps) >= 2 else None
    try:
        write_last_snapshot_json(snap_dir, prev_snapshot_dir=prev_snap)
    except Exception:
        pass

    # Update snapshots/latest.json with pointer to last_snapshot.json
    try:
        write_latest_json(snap_dir, manifest=manifest)
    except Exception:
        pass

    return snap_dir

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--light", action="store_true", help="Exclude data/raw/** from snapshot")
    args = ap.parse_args()
    out_dir = make_snapshot(light=args.light)
    print(f"Snapshot created at {out_dir}")
    print(f"Metadata: {(SNAPSHOTS / 'latest.json')}")
