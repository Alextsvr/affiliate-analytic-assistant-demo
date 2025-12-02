# scripts/make_snapshot.py
import json, re, sys, hashlib, argparse, time, os
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]

LATEST = ROOT / "latest.json"
SNAP_DIR = ROOT / "snapshots"
SNAP = SNAP_DIR / "last_snapshot.json"

DEFAULT_VERSION = "0.2.8.10"

WHITELIST_DIRS_FULL = ["configs","core","dashboard","modules","plugins_ext","data/demo","data/marts","data/raw"]
WHITELIST_DIRS_LIGHT = ["configs","core","dashboard","modules","plugins_ext","data/demo","data/marts"]

IGNORE_SUFFIXES = {".pyc", ".pyo"}
IGNORE_PARTS = {"__pycache__"}

HASH_BUCKETS = {
    "core": ["core"],
    "modules": ["modules"],
    "configs": ["configs", "plugins_ext/config"],
    "dashboard": ["dashboard"],
    "plugins_ext": ["plugins_ext"],
    "data": ["data"],
}

MODULE_MANIFEST_NAME = "module_config.json"

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def sha256_bucket(paths):
    dig = hashlib.sha256()
    for p in sorted(paths):
        dig.update(str(p.relative_to(ROOT)).encode("utf-8"))
        dig.update(sha256_file(p).encode("utf-8"))
    return dig.hexdigest()

def iter_files(roots):
    out = []
    for r in roots:
        base = ROOT / r
        if not base.exists(): continue
        if base.is_file():
            if base.suffix in IGNORE_SUFFIXES or any(p.name in IGNORE_PARTS for p in base.parents): continue
            out.append(base); continue
        for p in base.rglob("*"):
            if p.is_file():
                if p.suffix in IGNORE_SUFFIXES: continue
                if any(part in IGNORE_PARTS for part in p.parts): continue
                out.append(p)
    return out

def atomic_write_json(path: Path, payload: dict, retries: int = 5, sleep: float = 0.2):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    for i in range(retries):
        try:
            tmp.write_text(data, encoding="utf-8")
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == retries - 1: raise
            time.sleep(sleep)

def read_latest() -> dict:
    if LATEST.exists():
        try: return json.loads(LATEST.read_text(encoding="utf-8"))
        except Exception: return {}
    return {}

def write_latest(d: dict):
    LATEST.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

def read_core_version() -> str | None:
    vfile = ROOT / "core" / "version.py"
    if not vfile.exists(): return None
    text = vfile.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None

def normalize_version(v: str, meta: dict) -> str:
    return v

def detect_version() -> str:
    meta = read_latest()
    v = str(meta.get("version", "")).strip()
    if v: return normalize_version(v, meta)
    cv = read_core_version()
    if cv:
        meta["version"] = cv; write_latest(meta)
        print(f"[snapshot] version from core/version.py -> {cv}")
        return normalize_version(cv, meta)
    meta["version"] = DEFAULT_VERSION; write_latest(meta)
    print(f"[snapshot] fallback -> {DEFAULT_VERSION}")
    return DEFAULT_VERSION

def discover_modules():
    results = []
    modules_root = ROOT / "modules"
    if modules_root.exists():
        for cfg in modules_root.rglob(MODULE_MANIFEST_NAME):
            try: data = json.loads(cfg.read_text(encoding="utf-8"))
            except Exception: continue
            results.append({
                "name": data.get("name") or cfg.parent.name,
                "category": data.get("category", "unknown"),
                "version": data.get("version", "0.0.0"),
                "path": str(cfg.parent.relative_to(ROOT)).replace("\\", "/"),
            })
    peg = ROOT / "plugins_ext" / "module_config.json"
    if peg.exists():
        try:
            data = json.loads(peg.read_text(encoding="utf-8"))
            results.append({
                "name": data.get("name", "plugins_ext"),
                "category": data.get("category", "unknown"),
                "version": data.get("version", "0.0.0"),
                "path": "plugins_ext",
            })
        except Exception: pass
    return results

def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="include data/raw in snapshot")
    ap.add_argument("--retries", type=int, default=5, help="atomic write retries")
    ap.add_argument("--sleep", type=float, default=0.2, help="sleep between retries (sec)")
    return ap.parse_args()

def main():
    args = parse_args()
    prev = {}
    if SNAP.exists():
        try: prev = json.loads(SNAP.read_text(encoding="utf-8"))
        except Exception: prev = {}
    version = detect_version()
    roots = WHITELIST_DIRS_FULL if args.full else WHITELIST_DIRS_LIGHT
    files = [str(p.relative_to(ROOT)).replace("\\", "/") for p in iter_files(roots)]

    bucket_hashes = {}
    for bucket, dirs in HASH_BUCKETS.items():
        paths = iter_files(dirs)
        if paths: bucket_hashes[bucket] = sha256_bucket(paths)

    prev_files = set(prev.get("_files", []))
    cur_files = set(files)
    added = sorted(cur_files - prev_files)
    removed = sorted(prev_files - cur_files)

    payload = {
        "version": version,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "hashes": bucket_hashes,
        "modules": discover_modules(),
        "changes_since_last": {"added": added, "removed": removed},
        "_files": sorted(files),
    }

    atomic_write_json(SNAP, payload, retries=args.retries, sleep=args.sleep)
    print(f"[snapshot] wrote: {SNAP}")

    diff_path = SNAP.parent / "diff_LAST.txt"
    lines = []
    lines.append(f"version: {version}")
    lines.append(f"timestamp: {payload['timestamp']}")
    lines.append(f"added: {len(added)} files")
    for a in added[:200]: lines.append(f"  + {a}")
    lines.append(f"removed: {len(removed)} files")
    for r in removed[:200]: lines.append(f"  - {r}")
    diff_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[snapshot] diff written: {diff_path}")

if __name__ == "__main__":
    sys.exit(main())
