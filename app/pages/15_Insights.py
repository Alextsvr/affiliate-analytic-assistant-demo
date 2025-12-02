# app/pages/15_Insights.py
from __future__ import annotations
import os
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Insights • AAA", page_icon="💡", layout="wide")
st.title("💡 Insights — Top Movers & Mini‑Recommendations")

# ---------- helpers ----------
REQUIRED = ["date","source","campaign","adset","creative_id","geo","impressions","clicks","spend","conversions","revenue"]

def _ensure_session_df() -> pd.DataFrame | None:
    # 1) то, что загрузили на Overview
    df = st.session_state.get("df")
    if isinstance(df, pd.DataFrame) and not df.empty:
        return df

    # 2) локальный кэш между страницами
    try:
        import pyarrow as _pa  # noqa: F401
        import pyarrow.parquet as _pq  # noqa: F401
        if os.path.exists("cache/last_upload.parquet"):
            import io
            import pyarrow.parquet as pq
            with open("cache/last_upload.parquet", "rb") as f:
                table = pq.read_table(io.BytesIO(f.read()))
            df_cache = table.to_pandas()
            if not df_cache.empty:
                return df_cache
    except Exception:
        pass
    if os.path.exists("cache/last_upload.csv"):
        try:
            df_cache = pd.read_csv("cache/last_upload.csv")
            if not df_cache.empty:
                return df_cache
        except Exception:
            pass

    # 3) стандартные офлайн‑файлы
    for p in [
        "data/processed/metrics.csv",
        "data/processed/df_daily.csv",
        "data/processed.csv",
        "data/sample.csv",
    ]:
        if os.path.exists(p):
            try:
                return pd.read_csv(p)
            except Exception:
                pass
    return None


def _safe_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")

def _pct(a, b) -> float:
    # сначала проверяем NA, затем сравнение с нулём
    if pd.isna(b) or pd.isna(a):
        return np.nan
    try:
        b = float(b)
        a = float(a)
    except Exception:
        return np.nan
    if b == 0.0:
        return np.nan
    return (a - b) / b


def _weekly_rollup(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()

    # 1) неделя
    if "date" in d.columns:
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d = d.dropna(subset=["date"])
        d["week"] = d["date"].dt.to_period("W").dt.start_time
    else:
        d["week"] = pd.Timestamp("1970-01-01")

    # 2) числовые KPI
    for c in ["impressions","clicks","conversions"]:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0)
    for c in ["spend","revenue"]:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)

    # 3) ключи для группировки — только существующие
    keys = [c for c in ["source","campaign","geo","creative_id"] if c in d.columns]
    if not keys:
        d["__all__"] = "all"
        keys = ["__all__"]

    agg_cols = {c: "sum" for c in ["impressions","clicks","spend","conversions","revenue"] if c in d.columns}
    grp = d.groupby(keys + ["week"], dropna=False).agg(agg_cols).reset_index()

    # 4) производные
    if "impressions" in grp.columns and "clicks" in grp.columns:
        grp["CTR"] = np.where(grp["impressions"] > 0, grp["clicks"] / grp["impressions"], np.nan)
    if "clicks" in grp.columns and "spend" in grp.columns:
        grp["CPC"] = np.where(grp["clicks"] > 0, grp["spend"] / grp["clicks"], np.nan)
    if "clicks" in grp.columns and "conversions" in grp.columns:
        grp["CVR"] = np.where(grp["clicks"] > 0, grp["conversions"] / grp["clicks"], np.nan)
    if "conversions" in grp.columns and "spend" in grp.columns:
        grp["CPA"] = np.where(grp["conversions"] > 0, grp["spend"] / grp["conversions"], np.nan)
    if "spend" in grp.columns and "revenue" in grp.columns:
        grp["ROAS"] = np.where(grp["spend"] > 0, grp["revenue"] / grp["spend"], np.nan)

    return grp


def _last_two_weeks(dfw: pd.DataFrame):
    if dfw.empty:
        return None, None
    weeks = sorted(dfw["week"].unique())
    if len(weeks) == 1:
        return weeks[0], None
    return weeks[-1], weeks[-2]

def _make_movers(dfw: pd.DataFrame, metric: str, top_n: int = 10) -> pd.DataFrame:
    w2, w1 = _last_two_weeks(dfw)  # w2 — текущая, w1 — предыдущая
    if w2 is None:
        return pd.DataFrame()

    cur = dfw[dfw["week"].eq(w2)]
    prev = dfw[dfw["week"].eq(w1)] if w1 is not None else pd.DataFrame(columns=dfw.columns)

    # ключи для сравнения — только существующие
    keys = [c for c in ["source","campaign","geo","creative_id","__all__"] if c in dfw.columns]

    cur = cur[keys + [metric]].rename(columns={metric: "cur"})
    prev = prev[keys + [metric]].rename(columns={metric: "prev"})

    out = cur.merge(prev, on=keys, how="left")

    out["prev"] = pd.to_numeric(out["prev"], errors="coerce")
    out["cur"]  = pd.to_numeric(out["cur"], errors="coerce")

    out["abs_change"] = out["cur"] - out["prev"]
    mask = out["prev"].notna() & (out["prev"] != 0)
    out["pct_change"] = np.where(mask, (out["cur"] - out["prev"]) / out["prev"], np.nan)
    out["week"] = w2

    return out.sort_values("abs_change", key=lambda s: s.abs(), ascending=False).head(top_n)


def _recommendations(df: pd.DataFrame) -> list[dict]:
    """NA‑безопасные rule-based мини‑рекомендации."""
    recs: list[dict] = []

    def _f(x) -> float | None:
        try:
            v = float(x)
            if np.isfinite(v):
                return v
        except Exception:
            pass
        return None

    for _, r in df.iterrows():
        src = r.get("source", "")
        camp = r.get("campaign", "")
        geo = r.get("geo", "")
        cr  = r.get("creative_id", "")

        roas = _f(r.get("ROAS"))
        delta = _f(r.get("abs_change"))

        # пропускаем строки, где нет чисел
        if roas is None or delta is None:
            continue

        if roas >= 1.20 and delta > 0:
            recs.append({
                "action": "Increase budget",
                "why": f"ROAS {roas:.2f} ↑, {metric_label} +{delta:.2f} WoW",
                "where": f"{src} / {camp} / {geo} / {cr}",
            })
        elif roas <= 0.80 and delta < 0:
            recs.append({
                "action": "Cut budget",
                "why": f"ROAS {roas:.2f} ↓, {metric_label} {delta:.2f} WoW",
                "where": f"{src} / {camp} / {geo} / {cr}",
            })

    return recs


# ---------- data source ----------
df = _ensure_session_df()
if df is None or df.empty:
    st.info("Загрузите данные на странице Overview (или положите CSV в data/processed/*).")
    st.stop()

# ---------- filters ----------
with st.sidebar:
    st.subheader("Filters")
    metric_label = st.selectbox("Metric for movers", ["revenue","spend","conversions","clicks","impressions","ROAS"], index=0)
    top_n = st.slider("Top rows", 5, 30, 10)
    show_recs = st.checkbox("Show mini‑recommendations", value=True)

# ---------- weekly rollup ----------
dfw = _weekly_rollup(df)
if metric_label == "ROAS":
    base = _make_movers(dfw, "ROAS", top_n=top_n)
else:
    base = _make_movers(dfw, metric_label, top_n=top_n)

if base.empty:
    st.warning("Недостаточно данных для сравнения недель. Добавьте дат или метрик.")
    st.stop()

# подтянем факторы для рекомендаций
if "ROAS" not in base.columns and "ROAS" in dfw.columns:
    keys = [c for c in ["source","campaign","geo","creative_id","__all__","week"] if c in dfw.columns]
    join = dfw[keys + ["ROAS"]].copy()
    base = base.merge(join, on=[k for k in keys if k in base.columns], how="left")

# ---- styling helpers for movers table ----
def _style_movers(df: pd.DataFrame) -> "pd.io.formats.style.Styler":
    sty = df.style

    def _sign_bg(v):
        try:
            v = float(v)
        except Exception:
            return ""
        if v > 0:
            return "background-color: rgba(0, 128, 0, 0.15);"   # зелёный
        if v < 0:
            return "background-color: rgba(220, 20, 60, 0.15);" # красный
        return ""

    def _roas_bg(v):
        try:
            v = float(v)
        except Exception:
            return ""
        if v >= 1.20:
            return "background-color: rgba(0, 128, 0, 0.10);"
        if v <= 0.80:
            return "background-color: rgba(220, 20, 60, 0.10);"
        return ""

    for col in [c for c in ["abs_change", "pct_change"] if c in df.columns]:
        sty = sty.applymap(_sign_bg, subset=[col])

    if "ROAS" in df.columns:
        sty = sty.applymap(_roas_bg, subset=["ROAS"])

    # выравнивание и формат
    if "pct_change" in df.columns:
        sty = sty.format({"pct_change": lambda x: f"{x*100:+.1f}%" if pd.notna(x) else "—"})
    for c in ["cur", "prev", "abs_change", "ROAS"]:
        if c in df.columns:
            sty = sty.format({c: lambda x: f"{float(x):,.2f}" if pd.notna(x) else "—"})
    return sty


st.subheader("Top Movers (WoW)")

view = base.copy()

# динамически собираем видимые ключи
key_cols = [c for c in ["source","campaign","geo","creative_id","__all__"] if c in view.columns]
display_cols = key_cols + [c for c in ["week","cur","prev","abs_change","pct_change","ROAS"] if c in view.columns]

# колонка "Почему" (компактное объяснение)
def _fmt_num(x):
    try:
        return f"{float(x):,.2f}"
    except Exception:
        return "—"

def _fmt_pct(x):
    try:
        return f"{x*100:+.1f}%"
    except Exception:
        return "—"

whys = []
for _, r in view.iterrows():
    parts = []
    if "abs_change" in r and pd.notna(r["abs_change"]):
        arrow = "↑" if float(r["abs_change"]) > 0 else ("↓" if float(r["abs_change"]) < 0 else "→")
        parts.append(f"{metric_label} {arrow} {_fmt_num(r['abs_change'])}")
    if "pct_change" in r and pd.notna(r["pct_change"]):
        parts.append(_fmt_pct(r["pct_change"]) + " WoW")
    if "ROAS" in r and pd.notna(r["ROAS"]):
        parts.append(f"ROAS {float(r['ROAS']):.2f}")
    whys.append(" · ".join(parts) if parts else "—")

view["Why"] = whys
display_cols = display_cols + ["Why"]

st.dataframe(_style_movers(view[display_cols]), use_container_width=True)
st.caption("🟩 рост метрики / высокий ROAS (≥1.20) · 🟥 падение метрики / низкий ROAS (≤0.80)")

# ---------- recommendations ----------
if show_recs:
    st.subheader("Mini-Recommendations")
    recs = _recommendations(view)  # используем уже рассчитанные поля
    if not recs:
        st.caption("Нет очевидных рекомендаций по заданным порогам.")
    else:
        for r in recs:
            st.markdown(f"**{r['action']}** — {r['where']}  \n<small>{r['why']}</small>", unsafe_allow_html=True)


# ---------- export ----------
st.subheader("Export")

from io import BytesIO
from datetime import datetime, date as _date

def _safe_date(v) -> str:
    try:
        dt = pd.to_datetime(v, errors="coerce")
        if pd.isna(dt): return "na"
        return dt.date().isoformat()
    except Exception:
        return "na"

# run_id / mode
try:
    from app.ui_main import get_run_id as _get_run
    run = str(_get_run())
except Exception:
    run = "dev-run"

mode = st.session_state.get("mode", "Test")

# date range
start_str = _safe_date(base["week"].min() if "week" in base.columns else None)
end_str   = _safe_date(base["week"].max() if "week" in base.columns else None)

# metric safe
metric_safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in metric_label)
base_name = f"insights-{metric_safe}__run-{run}__mode-{mode}__{start_str}__{end_str}"

# CSV
csv_bytes = base.to_csv(index=False).encode("utf-8")
st.download_button("⬇️ CSV (Top Movers)", data=csv_bytes,
                   file_name=f"{base_name}.csv", mime="text/csv",
                   use_container_width=True)

# XLSX (xlsxwriter → openpyxl fallback)
def _xlsx_bytes(df_: pd.DataFrame) -> tuple[bytes|None, Exception|None]:
    buf = BytesIO()
    try:
        with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
            df_.to_excel(xw, index=False, sheet_name="movers")
        return buf.getvalue(), None
    except ModuleNotFoundError:
        try:
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as xw:
                df_.to_excel(xw, index=False, sheet_name="movers")
            return buf.getvalue(), None
        except Exception as e2:
            return None, e2
    except Exception as e:
        return None, e

xlsx_blob, xerr = _xlsx_bytes(base)
if xlsx_blob is not None:
    st.download_button("⬇️ XLSX (Top Movers)", data=xlsx_blob,
                       file_name=f"{base_name}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)
else:
    st.caption(f"XLSX unavailable: {xerr}. Install `XlsxWriter` or `openpyxl`.")
