# core/logging/run_context.py
from __future__ import annotations
import json, os, sys, uuid, time
from pathlib import Path
from datetime import datetime, timezone

_ROOT = Path(__file__).resolve().parents[2]  # repo root
_LOG_DIR = _ROOT / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)

# ---- run id / time ----
_RUN_ID = os.environ.get("AAA_RUN_ID") or uuid.uuid4().hex[:8]

def get_run_id() -> str:
    return _RUN_ID

def utc_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# ---- logger ----
_LOG_PATH = _LOG_DIR / f"aaa_{_RUN_ID}.log"

def _serialize(payload: dict) -> str:
    try:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        return json.dumps({"type": "log_error", "error": str(e)}, ensure_ascii=False)

def log_event(event: str, **kwargs) -> None:
    """
    Пишем одну строку JSON: {"ts": "...", "run_id": "...", "event": "ui_open", "page": "overview", ...}
    """
    payload = {
        "ts": utc_ts(),
        "run_id": get_run_id(),
        "event": event,
    }
    payload.update(kwargs or {})
    line = _serialize(payload)
    try:
        with _LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        # не падаем из-за логов
        print(line, file=sys.stderr)
