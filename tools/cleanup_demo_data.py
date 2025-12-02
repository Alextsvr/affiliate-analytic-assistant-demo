from __future__ import annotations
import argparse, shutil, sys
from pathlib import Path
import re

def find_raw_uploads(root: Path) -> list[Path]:
    return [p for p in (root).rglob("*") if p.is_file() and re.search(r"raw_upload", p.name, re.IGNORECASE)]

def main():
    parser = argparse.ArgumentParser(description="Move demo raw_upload_* files to data/staging (or delete).")
    parser.add_argument("--root", type=str, default=".", help="Project root (default: current).")
    parser.add_argument("--apply", action="store_true", help="Apply changes (move). If not set, dry-run.")
    parser.add_argument("--delete", action="store_true", help="Delete instead of moving to staging.")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    staging = root / "data" / "staging"
    staging.mkdir(parents=True, exist_ok=True)

    raw_files = find_raw_uploads(root / "data")
    if not raw_files:
        print("No raw_upload_* files found under data/. Nothing to do.")
        return 0

    print(f"Found {len(raw_files)} raw_upload_* files.")
    for p in raw_files:
        rel = p.relative_to(root)
        if args.delete:
            print(f"DELETE  {rel}")
            if args.apply:
                p.unlink(missing_ok=True)
        else:
            dest = staging / p.name
            print(f"MOVE    {rel}  ->  data/staging/{p.name}")
            if args.apply:
                try:
                    shutil.move(str(p), str(dest))
                except Exception as e:
                    print(f"  ! move failed: {e}")
    if not args.apply:
        print("\nDry-run only. Use --apply to perform actions.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
