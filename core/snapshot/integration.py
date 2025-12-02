# -*- coding: utf-8 -*-
"""
Integration stub: call write_last_snapshot_json() after snapshot to keep root file in sync.
"""
from __future__ import annotations
from core.snapshot.last_snapshot import write_last_snapshot_json

def refresh_last_snapshot_file() -> None:
    try:
        write_last_snapshot_json()
    except Exception:
        pass
