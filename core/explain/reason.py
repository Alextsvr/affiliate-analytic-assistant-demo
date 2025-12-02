# -*- coding: utf-8 -*-
"""
EXP1: Reason data structure for recommendations.
Schema:
  reason: {
    "fact": str,                   # short human-readable fact that triggered the advice
    "threshold": float | null,     # numeric threshold that was crossed (if applicable)
    "direction": "up"|"down"|"neutral",  # trend/delta direction w.r.t threshold
    "confidence": float            # 0..1 confidence level of this reason
  }
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional, List

DIRECTION_VALUES = {"up", "down", "neutral"}

@dataclass
class Reason:
    fact: str
    threshold: Optional[float] = None
    direction: str = "neutral"
    confidence: float = 0.5

    def __post_init__(self):
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.fact, str) or not self.fact.strip():
            raise ValueError("reason.fact must be non-empty string")
        if self.direction not in DIRECTION_VALUES:
            raise ValueError(f"reason.direction must be one of {sorted(DIRECTION_VALUES)}")
        if self.threshold is not None and not isinstance(self.threshold, (int, float)):
            raise ValueError("reason.threshold must be a number or None")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError("reason.confidence must be within [0, 1]")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        # normalize types
        if d["threshold"] is not None:
            d["threshold"] = float(d["threshold"])
        d["confidence"] = float(d["confidence"])
        return d

    @staticmethod
    def from_dict(obj: Dict[str, Any]) -> "Reason":
        if obj is None:
            raise ValueError("reason object is None")
        return Reason(
            fact=str(obj.get("fact", "")).strip(),
            threshold=obj.get("threshold", None),
            direction=str(obj.get("direction", "neutral")),
            confidence=float(obj.get("confidence", 0.5)),
        )

def json_schema() -> Dict[str, Any]:
    return {
        "type": "object",
        "required": ["fact", "direction", "confidence"],
        "additionalProperties": False,
        "properties": {
            "fact": {"type": "string", "minLength": 1},
            "threshold": {"type": ["number", "null"]},
            "direction": {"type": "string", "enum": sorted(DIRECTION_VALUES)},
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        },
    }
