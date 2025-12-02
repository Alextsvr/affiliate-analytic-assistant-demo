# build/snapshot.py — формирует dist/build_snapshot.json
from __future__ import annotations
import hashlib, json, os, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
APP  = ROOT / "app" / "ui_main.py"

# что исключаем из снапшота, чтобы не раздувать файл
EXCLUDE_GLOBS = {
    ".git/**", ".venv/**", "**/__pycache__/**", "dist/**", "logs/**", "artifacts/**",
    "data/raw/**", "*.zip", "*.log", "*.tmp", "*.bak",
}

def load_version() -> str:
    # читаем версию из app/ui_main.py: VERSION = "AAA Alpha X.Y.Z"
    if not APP.exists():
        return "UNKNOWN"
    text = APP.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'^VERSION\s*=\s*["\'](.+?)["\']', text, flags=re.M)
    return m.group(1) if m else "UNKNOWN"

def git_commit() -> str | None:
    head = ROOT / ".git" / "HEAD"
    if not head.exists():
        return None
    ref = head.read_text().strip()
    if ref.startswith("ref:"):
        ref_path = ROOT / ".git" / ref.split(":",1)[1].strip()
        return ref_path.read_text().strip() if ref_path.exists() else None
    return ref or None

def should_exclude(path: Path) -> bool:
    from fnmatch import fnmatch
    rel = path.relative_to(ROOT).as_posix()
    for pat in EXCLUDE_GLOBS:
        if fnmatch(rel, pat):
            return True
    return False

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def collect_files() -> list[Path]:
    files = []
    for p in ROOT.rglob("*"):
        if p.is_file() and not should_exclude(p):
            files.append(p)
    return files

def main() -> int:
    DIST.mkdir(parents=True, exist_ok=True)
    files = collect_files()

    total_size = 0
    items = []
    for p in sorted(files):
        try:
            sz = p.stat().st_size
            total_size += sz
            items.append({
                "path": p.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(p),
                "size": sz,
            })
        except Exception as e:
            items.append({
                "path": p.relative_to(ROOT).as_posix(),
                "error": str(e),
            })

    snap = {
        "version": load_version(),
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": git_commit(),
        "file_count": len(items),
        "total_size": total_size,
        "excludes": sorted(EXCLUDE_GLOBS),
        "files": items,
    }

    out_path = DIST / "build_snapshot.json"
    (DIST / "build_snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(items)} files, {total_size} bytes)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
