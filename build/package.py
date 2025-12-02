# build/package.py
from __future__ import annotations
import json, os, sys, zipfile, fnmatch, pathlib, re, hashlib, time
from typing import Iterable

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
CONFIG_PATH = BUILD / "package_config.json"

# ----------------------- helpers -----------------------
def read_version() -> str:
    """
    Read human-readable version string by calling build/read_version.py.
    Falls back to default_version from package_config.json if the script
    isn't available or fails.
    """
    default_version = "0.0.0"
    try:
        cfg = load_config()
        default_version = cfg.get("default_version", default_version)
    except Exception:
        pass

    try:
        import subprocess, sys as _sys
        res = subprocess.run([_sys.executable, str(BUILD / "read_version.py")],
                             capture_output=True, text=True, check=True)
        out = (res.stdout or "").strip()
        if "\n" in out:
            out = out.splitlines()[-1].strip()
        out = re.sub(r"^[^A-Za-z0-9]+", "", out)
        return out or default_version
    except Exception:
        return default_version

def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)

def sanitize(s: str) -> str:
    s = re.sub(r"\s+", "_", s.strip())
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s)
    s = re.sub(r"__+", "_", s)
    return s.strip("_")

def iter_files() -> Iterable[pathlib.Path]:
    for p in ROOT.rglob("*"):
        if p.is_file():
            yield p

def should_include(path: pathlib.Path, includes: list[str], excludes: list[str]) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    def match_any(patterns):
        return any(fnmatch.fnmatch(rel, pat) for pat in patterns)
    ok = match_any(includes) if includes else True
    if not ok:
        return False
    if excludes and match_any(excludes):
        return False
    return True

def file_sha256(path: pathlib.Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()

def make_snapshot(root: pathlib.Path, version: str, includes: list[str], excludes: list[str]) -> dict:
    files = []
    for f in iter_files():
        if should_include(f, includes, excludes):
            try:
                st = f.stat()
                files.append({
                    "path": f.relative_to(root).as_posix(),
                    "size": st.st_size,
                    "mtime": int(st.st_mtime),
                    "sha256": file_sha256(f),
                })
            except Exception as e:
                files.append({
                    "path": f.relative_to(root).as_posix(),
                    "error": str(e),
                })
    files.sort(key=lambda x: x.get("path",""))
    return {
        "version": version,
        "created_utc": int(time.time()),
        "root": str(root),
        "count": len(files),
        "files": files,
    }

# ----------------------- main -----------------------
def main():
    cfg = load_config()
    version = read_version()
    includes = cfg.get("includes", ["**/*"])
    excludes = cfg.get("excludes", [])

    # enforce launchers always included
    mandatory = ["run_windows.bat", "run_mac.sh", "run_linux.sh"]
    for m in mandatory:
        if m not in includes:
            includes.append(m)

    name_tpl = cfg.get("archive_name_template", "AAA_{version}.zip")

    DIST.mkdir(parents=True, exist_ok=True)

    arc_name = name_tpl.format(version=sanitize(version))
    arc_path = DIST / arc_name

    snapshot = make_snapshot(ROOT, version, includes, excludes)

    snap_path = ROOT / "build_snapshot.json"
    try:
        with snap_path.open("w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"WARNING: failed to write {snap_path}: {e}", file=sys.stderr)

    count = 0
    with zipfile.ZipFile(arc_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("artifacts/build_snapshot.json", json.dumps(snapshot, ensure_ascii=False, indent=2))
        for f in iter_files():
            if should_include(f, includes, excludes):
                rel = f.relative_to(ROOT).as_posix()
                if rel == "build_snapshot.json":
                    continue
                zf.write(f, rel)
                count += 1

    print(f"Built: {arc_path} ({count} files)")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
