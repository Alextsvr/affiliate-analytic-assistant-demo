
from __future__ import annotations
import pandas as pd
def load_metrics(path: str) -> pd.DataFrame:
    from core.utils.jsonl_io import read_jsonl
    return read_jsonl(path)
def compute_insights(df: pd.DataFrame, period_days: int = 30):
    if df.empty: return {"wow_growth": [], "top_geo_by_ctr": [], "anomalies": []}
    df = df.copy()
    for col in ["interest_index","new_creatives","ctr","cpc","cpm","cr"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["date"] = pd.to_datetime(df["date"])
    latest = df["date"].max()
    week_df = df[df["date"] > latest - pd.Timedelta(days=7)]
    prev_df = df[(df["date"] <= latest - pd.Timedelta(days=7)) & (df["date"] > latest - pd.Timedelta(days=14))]
    curr = week_df.groupby(["source","geo","topic"], as_index=False)["interest_index"].mean().rename(columns={"interest_index":"curr"})
    prev = prev_df.groupby(["source","geo","topic"], as_index=False)["interest_index"].mean().rename(columns={"interest_index":"prev"})
    m = pd.merge(curr, prev, on=["source","geo","topic"], how="left")
    m["wow"] = (m["curr"] - m["prev"]) / m["prev"].replace(0, pd.NA)
    wow_top = m.sort_values("wow", ascending=False).head(10).fillna(0)
    last30 = df[df["date"] >= latest - pd.Timedelta(days=period_days)]
    geo_ctr = last30.groupby("geo", as_index=False)["ctr"].mean().sort_values("ctr", ascending=False).head(10)
    ctr_by_day = last30.groupby("date", as_index=False)["ctr"].mean()
    z = (ctr_by_day["ctr"] - ctr_by_day["ctr"].mean()) / (ctr_by_day["ctr"].std(ddof=0) or 1)
    anomalies = ctr_by_day.loc[z.abs() > 2]
    return {"wow_growth": wow_top.to_dict("records"), "top_geo_by_ctr": geo_ctr.to_dict("records"), "anomalies": anomalies.to_dict("records"), "latest_date": str(latest.date())}
