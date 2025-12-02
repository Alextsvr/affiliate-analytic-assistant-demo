import os, pandas as pd
from core.utils.jsonl_io import write_jsonl
from core.utils.io_parquet import write_parquet

def build_marts(df: pd.DataFrame, data_dir: str = "data", prefix: str = ""):
    marts_dir = os.path.join(data_dir, "marts")
    os.makedirs(marts_dir, exist_ok=True)
    suf = f"{prefix}_" if prefix else ""

    write_jsonl(os.path.join(marts_dir, f"{suf}metrics.jsonl"), df)
    write_parquet(os.path.join(data_dir,'cache', f"{suf}metrics.parquet"), df)

    agg_day = df.groupby("date", as_index=False).agg({
        "interest_index":"mean","new_creatives":"sum","ctr":"mean","cpc":"mean","cpm":"mean","cr":"mean"
    })
    write_jsonl(os.path.join(marts_dir, f"{suf}agg_by_day.jsonl"), agg_day)
    write_parquet(os.path.join(data_dir,'cache', f"{suf}agg_by_day.parquet"), agg_day)

    for basis in ["source","geo","topic"]:
        agg = df.groupby([basis,"date"], as_index=False).agg({
            "interest_index":"mean","new_creatives":"sum","ctr":"mean","cpc":"mean","cpm":"mean","cr":"mean"
        })
        write_jsonl(os.path.join(marts_dir, f"{suf}agg_by_{basis}.jsonl"), agg)
        write_parquet(os.path.join(data_dir,'cache', f"{suf}agg_by_{basis}.parquet"), agg)
