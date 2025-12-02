import json, os, tempfile
from ..logging.run_context import get_run_id, utc_ts

def _ensure_dir(path: str):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except Exception:
        pass

def write_snapshot_atomic(path: str, payload: dict):
    _ensure_dir(path)
    payload = dict(payload or {})
    payload.setdefault("run_id", get_run_id())
    payload.setdefault("timestamp", utc_ts())
    dirpath = os.path.dirname(path) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_snapshot_", dir=dirpath)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
        print(f"[{utc_ts()}] [run_id={get_run_id()}] SNAPSHOT_WRITTEN path={path}")
    except Exception as e:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass
        print(f"[{utc_ts()}] [run_id={get_run_id()}] SNAPSHOT_ERROR path={path} err={e}")
        raise
