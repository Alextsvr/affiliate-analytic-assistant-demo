# -*- coding: utf-8 -*-
"""
SNAP3: Auto diff between the two latest snapshots.
Writes a human-readable report to snapshots/diff_LAST.txt
"""
from __future__ import annotations
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = ROOT / "snapshots"
DIFF_PATH = SNAPSHOTS / "diff_LAST.txt"

def _load_manifest(snap_dir: Path) -> dict:
    mf = snap_dir / "manifest.json"
    if not mf.exists():
        raise FileNotFoundError(f"manifest not found in {snap_dir}")
    return json.loads(mf.read_text(encoding="utf-8"))

def _index_files(manifest: dict) -> dict:
    return { f["path"]: f.get("sha256") for f in manifest.get("files", []) }

def _list_snapshots() -> list[Path]:
    if not SNAPSHOTS.exists():
        return []
    items = [p for p in SNAPSHOTS.iterdir() if p.is_dir() and (p / "manifest.json").exists()]
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return items

def write_latest_diff() -> Path:
    snaps = _list_snapshots()
    if len(snaps) < 2:
        DIFF_PATH.write_text("Not enough snapshots to diff (need at least 2).\n", encoding="utf-8")
        return DIFF_PATH

    a, b = snaps[1], snaps[0]  # a=previous, b=latest
    man_a = _load_manifest(a)
    man_b = _load_manifest(b)
    idx_a = _index_files(man_a)
    idx_b = _index_files(man_b)

    set_a = set(idx_a.keys())
    set_b = set(idx_b.keys())

    added = sorted(list(set_b - set_a))
    removed = sorted(list(set_a - set_b))
    common = set_a & set_b
    changed = sorted([p for p in common if idx_a.get(p) != idx_b.get(p)])

    lines = []
    lines.append("# Snapshot Diff Report")
    lines.append(f"Previous: {a.name}")
    lines.append(f"Latest  : {b.name}")
    lines.append(f"Mode    : prev.light={man_a.get('light')}, latest.light={man_b.get('light')}")
    lines.append("")
    lines.append(f"Summary: added={len(added)}, removed={len(removed)}, changed={len(changed)}")
    lines.append("")
    if added:
        lines.append("## Added")
        lines.extend([f"+ {p}" for p in added[:500]])
        if len(added) > 500:
            lines.append(f"... and {len(added)-500} more")
        lines.append("")
    if removed:
        lines.append("## Removed")
        lines.extend([f"- {p}" for p in removed[:500]])
        if len(removed) > 500:
            lines.append(f"... and {len(removed)-500} more")
        lines.append("")
    if changed:
        lines.append("## Changed")
        lines.extend([f"* {p}" for p in changed[:500]])
        if len(changed) > 500:
            lines.append(f"... and {len(changed)-500} more")
        lines.append("")

    DIFF_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return DIFF_PATH

if __name__ == "__main__":
    out = write_latest_diff()
    print("Wrote diff:", out)
