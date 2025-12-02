# -*- coding: utf-8 -*-
"""
Helpers to work with reason in recommendation payloads without changing existing generators.
"""
from __future__ import annotations
from typing import Any, Dict, List, Iterable
from .reason import Reason

def ensure_reason(reco: Dict[str, Any], default_confidence: float = 0.6) -> Dict[str, Any]:
    """Ensure recommendation dict has a valid 'reason' object. If missing, inject neutral placeholder."""
    if "reason" in reco and isinstance(reco["reason"], dict):
        try:
            r = Reason.from_dict(reco["reason"])
            reco["reason"] = r.to_dict()
            return reco
        except Exception:
            pass
    # Build a neutral placeholder based on common fields if present
    fact = reco.get("why") or reco.get("explain") or "Threshold condition met"
    reason = Reason(fact=str(fact), threshold=None, direction="neutral", confidence=default_confidence)
    reco["reason"] = reason.to_dict()
    return reco

def ensure_reason_list(items: Iterable[Dict[str, Any]], default_confidence: float = 0.6) -> List[Dict[str, Any]]:
    return [ensure_reason(dict(x), default_confidence=default_confidence) for x in items]
