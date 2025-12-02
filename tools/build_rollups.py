#!/usr/bin/env python3
"""
Build daily rollups (aggregated KPIs) from partitioned parquet.
Usage:
    python tools/build_rollups.py
Output:
    Partitioned parquet in data/rollups/date=YYYY-MM-DD/...
"""
import os
import duckdb
from pathlib import Path

PARQUET_DIR = "data/parquet"
ROLLOUT_DIR = "data/rollups"

SQL = """
WITH base AS (
  SELECT
    date,
    geo,
    source,
    SUM(impressions) AS impressions,
    SUM(clicks) AS clicks,
    SUM(spend) AS spend,
    SUM(conversions) AS conversions,
    SUM(revenue) AS revenue
  FROM read_parquet('{parquet_glob}')
  GROUP BY 1,2,3
)
SELECT *,
  (CASE WHEN impressions>0 THEN clicks*1.0/impressions ELSE 0 END) AS ctr,
  (CASE WHEN clicks>0 THEN conversions*1.0/clicks ELSE 0 END) AS cr,
  (CASE WHEN clicks>0 THEN spend*1.0/clicks ELSE NULL END) AS ecpc,
  (CASE WHEN conversions>0 THEN spend*1.0/conversions ELSE NULL END) AS ecpa,
  (CASE WHEN spend>0 THEN revenue*1.0/spend ELSE NULL END) AS roas
FROM base
"""

def main():
    os.makedirs(ROLLOUT_DIR, exist_ok=True)
    con = duckdb.connect()
    parquet_glob = os.path.join(PARQUET_DIR, "**/*.parquet")
    df = con.execute(SQL.format(parquet_glob=parquet_glob)).fetch_df()
    df.to_parquet(ROLLOUT_DIR, partition_cols=["date"], engine="pyarrow", index=False)
    print(f"[rollups] {len(df)} rows aggregated into {ROLLOUT_DIR}")

if __name__ == "__main__":
    main()
