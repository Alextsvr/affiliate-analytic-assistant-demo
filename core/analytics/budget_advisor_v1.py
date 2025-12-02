import pandas as pd
import yaml
import numpy as np
from pathlib import Path

CONFIG_PATH = Path("configs/budget_advisor.yaml")

def load_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

def budget_advisor(df: pd.DataFrame) -> pd.DataFrame:
    # Ensure necessary columns exist
    needed = {"geo","campaign","spend","revenue"}
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns for budget advisor: {missing}")

    cfg = load_config()
    min_change = float(cfg.get("min_change_pct", 10.0))
    # We keep conf_interval for future methods; margin uses 95% z right now
    roi_inc = float(cfg.get("roi_increase_threshold", 0.2))
    roi_dec = float(cfg.get("roi_decrease_threshold", 0.05))

    groups = df.groupby(["geo","campaign"], dropna=False)
    rows = []
    for (geo, campaign), g in groups:
        spend = float(g["spend"].sum())
        revenue = float(g["revenue"].sum())
        roi = (revenue - spend) / spend if spend > 0 else 0.0

        # Simple CI for revenue using normal approx (demo-friendly)
        rev = g["revenue"].astype(float)
        n = max(len(rev), 1)
        std = float(rev.std(ddof=1)) if n > 1 else 0.0
        z = 1.96
        se = std / np.sqrt(n) if n > 1 else 0.0
        margin = z * se
        lower = revenue - margin
        upper = revenue + margin

        # Rule-based recommendation
        action = "hold"
        change = 0.0
        reason = "ROI within acceptable range"
        if roi > roi_inc:
            action = "increase"
            change = +min_change
            reason = f"ROI {roi:.2f} > {roi_inc:.2f}"
        elif roi < roi_dec:
            action = "decrease"
            change = -min_change
            reason = f"ROI {roi:.2f} < {roi_dec:.2f}"

        rec_spend = spend * (1 + change/100.0) if spend > 0 else 0.0

        rows.append({
            "geo": geo,
            "campaign": campaign,
            "current_spend": spend,
            "recommended_spend": rec_spend,
            "change_pct": change if spend > 0 else 0.0,
            "roi": roi,
            "rev_CI_lower": lower,
            "rev_CI_upper": upper,
            "action": action,
            "reason": reason
        })

    return pd.DataFrame(rows)
