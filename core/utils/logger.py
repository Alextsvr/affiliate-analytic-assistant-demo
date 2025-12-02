# -*- coding: utf-8 -*-
"""
Project logger with run_id, timings, rows and sizes helpers.
Backwards-compatible: get_logger(name: Optional[str]) is allowed.
"""
import logging, sys, time
from pathlib import Path
from typing import Optional
from .run_context import ensure_run_id

_ROOT_LOGGER: Optional[logging.Logger] = None
_START_TS = time.perf_counter()

def _setup_root_logger() -> logging.Logger:
    global _ROOT_LOGGER
    if _ROOT_LOGGER:
        return _ROOT_LOGGER
    rid = ensure_run_id()
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    log_path = logs_dir / f"app_{rid}.log"

    # базовая конфигурация один раз
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )
    _ROOT_LOGGER = logging.getLogger("AAA")
    _ROOT_LOGGER.info(f"run_id={rid}")
    return _ROOT_LOGGER

def setup_logging() -> logging.Logger:
    """Сохраняем старое имя функции."""
    return _setup_root_logger()

def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Совместимая версия. Если name передан — возвращаем дочерний логгер.
    Старые вызовы get_logger("plugins.registry") будут работать.
    """
    root = _setup_root_logger()
    if name and name != root.name:
        return root.getChild(name)
    return root

def log_timing(step: str, elapsed_sec: float | None = None):
    if elapsed_sec is None:
        elapsed_sec = time.perf_counter() - _START_TS
    get_logger().info(f"timing step={step} took={elapsed_sec:.3f}s")

def log_rows(name: str, rows: int):
    get_logger().info(f"rows name={name} count={rows}")

def log_size(name: str, bytes_count: int | None = None):
    if bytes_count is not None:
        get_logger().info(f"size name={name} bytes={bytes_count}")
