# app/pages/10_Forecast.py — Forecast v1 (robust standalone)
import pathlib
import numpy as np
import pandas as pd
import streamlit as st
from io import BytesIO

from datetime import datetime, date as _date

st.set_page_config(page_title="Forecast", layout="wide")
st.title("Forecast")

# ---------- try core model, else graceful fallback ----------
try:
    from core.analyze.forecasting import forecast_quantiles as _core_forecast
except Exception:
    _core_forecast = None

def _to_num(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    s = s.astype("string").str.strip()
    s = s.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    # грубая зачистка: валюта/пробелы/тысячные/запятая
    s = s.str.replace(r"[^\d.,\-+]", "", regex=True)
    s = s.str.replace("\u00A0", "", regex=False).str.replace(" ", "", regex=False)
    s = s.str.replace(r"(?<=\d),(?=\d{3}(\D|$))", "", regex=True)
    s = s.str.replace(r"(?<=\d),(?=\d(\D|$))", ".", regex=True)
    return pd.to_numeric(s, errors="coerce")

class _FallbackResult:
    def __init__(self, history, forecast, metrics):
        self.history = history
        self.forecast = forecast
        self.metrics = metrics

def _fallback_forecast(agg: pd.DataFrame, date_col: str, value_col: str,
                       history_days: int, horizon: int, conf: float) -> _FallbackResult:
    """
    Лёгкий офлайн-фолбэк:
    - базовая линия = скользящее среднее по окну min(14, history_days)
    - интервалы = эмпирические квантили остатков из истории
    """
    df = agg.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df = df.dropna(subset=[date_col]).sort_values(date_col)
    df[value_col] = _to_num(df[value_col]).fillna(0.0)

    # берём последние history_days как «историю»
    if len(df) > history_days:
        df_hist = df.iloc[-history_days:].copy()
    else:
        df_hist = df.copy()

    win = max(3, min(14, len(df_hist)))
    mu = df_hist[value_col].rolling(win, min_periods=max(3, win//2)).mean()
    resid = (df_hist[value_col] - mu).dropna()
    p_lo, p_hi = (1 - conf) / 2.0, 1 - (1 - conf) / 2.0
    lo_q = np.quantile(resid, p_lo) if len(resid) else 0.0
    hi_q = np.quantile(resid, p_hi) if len(resid) else 0.0

    # прогноз = последнее среднее значение
    baseline = float(mu.iloc[-1] if not mu.dropna().empty else df_hist[value_col].iloc[-1])
    future_dates = pd.date_range(df_hist[date_col].iloc[-1] + pd.Timedelta(days=1),
                                 periods=horizon, freq="D")
    yhat = np.full(horizon, baseline, dtype=float)

    fcst = pd.DataFrame({
        "date": future_dates,
        "yhat": yhat,
        "q_lo": yhat + lo_q,
        "q_hi": yhat + hi_q,
    })
    hist = df_hist.rename(columns={value_col: value_col})[[date_col, value_col]].copy()
    hist.columns = ["date", value_col]

    metrics = {
        "n": int(len(df_hist)),
        "mape": float(np.mean(np.abs(resid / (mu.dropna() + 1e-9)))) if len(resid) else None,
        "coverage": None,
    }
    return _FallbackResult(history=hist, forecast=fcst, metrics=metrics)

def forecast_quantiles(agg: pd.DataFrame, date_col: str, value_col: str,
                       history_days: int, horizon: int, conf: float):
    if _core_forecast is not None:
        try:
            return _core_forecast(agg, date_col=date_col, value_col=value_col,
                                  history_days=history_days, horizon=horizon, conf=conf)
        except Exception as e:
            st.warning(f"Core forecasting unavailable, using fallback ({e}).")
    return _fallback_forecast(agg, date_col, value_col, history_days, horizon, conf)

# ---------- data source ----------
root = pathlib.Path(__file__).resolve().parents[2]
unified_path = root / "data" / "final" / "unified.parquet"

with st.sidebar:
    st.header("Данные и параметры")
    src_opt = "unified.parquet" if unified_path.exists() else "Upload CSV/Parquet"
    source = st.radio("Источник данных",
                      options=["unified.parquet", "Upload CSV/Parquet"],
                      index=0 if unified_path.exists() else 1, horizontal=False)
    up = st.file_uploader("CSV/Parquet", type=["csv", "parquet"])

# load
df = None
if source == "unified.parquet" and unified_path.exists():
    try:
        df = pd.read_parquet(unified_path)
    except Exception as e:
        st.warning(f"Не удалось загрузить unified.parquet: {e}")

if df is None and up is not None:
    try:
        if up.name.lower().endswith(".csv"):
            df = pd.read_csv(up)
        else:
            import io, pyarrow.parquet as pq
            table = pq.read_table(io.BytesIO(up.read()))
            df = table.to_pandas()
    except Exception as e:
        st.error(f"Ошибка чтения файла: {e}")

if df is None or df.empty:
    st.info("Загрузите CSV/Parquet или сформируйте unified.parquet (data/final/unified.parquet).")
    st.stop()

# ---------- columns & filters ----------
cols_l = {c.lower(): c for c in df.columns}
date_col = cols_l.get("date") or cols_l.get("dt") or "date"
if date_col not in df.columns:
    st.error("В данных нет поля даты (`date`)."); st.stop()

expected_metrics = ["revenue", "conversions", "clicks", "impressions", "spend", "cost"]
available = [m for m in expected_metrics if m in cols_l]
if not available:
    st.error("Не найдены метрики из списка: revenue/clicks/conversions/impressions/spend/cost"); st.stop()
metric_col = cols_l[available[0]]

with st.sidebar:
    metric_col = st.selectbox("Метрика", options=[cols_l[m] for m in available], index=0)
    hist = st.slider("История (дней)", 7, 180, 60)
    horizon = st.slider("Горизонт прогноза (дней)", 1, 180, 14)
    conf = st.slider("Доверие (%)", 50, 95, 95, step=1) / 100.0
    # авто‑фильтры (если есть колонки)
    geo = st.multiselect("GEO", sorted(df[cols_l["geo"]].dropna().unique()) if "geo" in cols_l else [])
    source_f = st.multiselect("Источник", sorted(df[cols_l["source"]].dropna().unique()) if "source" in cols_l else [])
    campaign = st.multiselect("Кампания", sorted(df[cols_l["campaign"]].dropna().unique()) if "campaign" in cols_l else [])

# filters
q = df.copy()
if geo and "geo" in cols_l:       q = q[q[cols_l["geo"]].isin(geo)]
if source_f and "source" in cols_l: q = q[q[cols_l["source"]].isin(source_f)]
if campaign and "campaign" in cols_l: q = q[q[cols_l["campaign"]].isin(campaign)]

# numeric metric & aggregate by day
q[metric_col] = _to_num(q[metric_col]).fillna(0.0)
agg = (q.groupby(date_col, as_index=False)[metric_col].sum()
         .sort_values(by=date_col))
if agg.empty:
    st.info("Недостаточно данных для выбранных фильтров/метрики."); st.stop()

# ---------- forecast ----------
res = forecast_quantiles(agg, date_col=date_col, value_col=metric_col,
                         history_days=hist, horizon=horizon, conf=conf)

if res.history.empty or res.forecast.empty:
    st.info("Недостаточно данных для прогноза."); st.stop()

# ---------- plot ----------
import plotly.graph_objects as go

fig = go.Figure()
fig.add_trace(go.Scatter(x=res.history["date"], y=res.history[metric_col],
                         name="История", mode="lines"))
fig.add_trace(go.Scatter(x=res.forecast["date"], y=res.forecast.get("yhat", res.forecast[metric_col] if metric_col in res.forecast else None),
                         name="Прогноз", mode="lines"))

# интервалы (если есть)
lo_col = next((c for c in res.forecast.columns if c.lower().startswith(("q_lo", "q05", "q5"))), None)
hi_col = next((c for c in res.forecast.columns if c.lower().startswith(("q_hi", "q95"))), None)
if lo_col and hi_col:
    fig.add_trace(go.Scatter(x=res.forecast["date"], y=res.forecast[hi_col],
                             name=f"Upper ({int(conf*100)}%)", mode="lines", line=dict(width=0)))
    fig.add_trace(go.Scatter(x=res.forecast["date"], y=res.forecast[lo_col],
                             name=f"Lower ({int(conf*100)}%)", mode="lines", fill="tonexty",
                             line=dict(width=0), fillcolor="rgba(0,0,0,0.08)"))
fig.update_layout(height=520, margin=dict(l=20, r=20, t=40, b=20))
st.plotly_chart(fig, use_container_width=True)

# ---------- backtest / metrics ----------
st.subheader("Качество (backtest)")
st.write(f"- Точек в истории: **{res.metrics.get('n', 0)}**")
mape = res.metrics.get("mape")
cov = res.metrics.get("coverage")
if mape is not None: st.write(f"- Средняя ошибка MAPE (1-step): **{mape*100:.1f}%**")
if cov  is not None: st.write(f"- Эмпирическое покрытие {int(conf*100)}% интервала: **{cov*100:.1f}%**")
st.caption("Если ядро недоступно, используется fallback: скользящее среднее + эмпирические интервалы по остаткам.")

# ---------- export ----------
# ---------- export ----------
from io import BytesIO
import json

st.subheader("Экспорт прогноза")

# helpers
def _safe_date(v) -> str:
    try:
        dt = pd.to_datetime(v, errors="coerce")
        if pd.isna(dt): return "na"
        return dt.date().isoformat()
    except Exception:
        return "na"

# ids & context
try:
    from app.ui_main import get_run_id as _get_run
    run = str(_get_run())
except Exception:
    run = "dev-run"

mode = st.session_state.get("mode", "Test")
start_str = _safe_date(res.history["date"].min() if not res.history.empty else None)
end_str   = _safe_date(res.forecast["date"].max() if not res.forecast.empty else None)

# включим имя метрики в файлы
metric_safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in metric_col)
base = f"forecast-{metric_safe}__run-{run}__mode-{mode}__{start_str}__{end_str}"

# CSV
csv_bytes = res.forecast.to_csv(index=False).encode("utf-8")
st.download_button("⬇️ CSV", data=csv_bytes, file_name=f"{base}.csv",
                   mime="text/csv", use_container_width=True)

# JSONL (utf-8, ensure_ascii=False)
def _norm_json_val(v):
    if isinstance(v, (pd.Timestamp, datetime, _date)):
        try:
            return pd.to_datetime(v).to_pydatetime().isoformat()
        except Exception:
            return str(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        # Приводим NaN/inf к None, чтобы не падало
        return None if (np.isnan(v) or np.isinf(v)) else float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v

records = res.forecast.to_dict(orient="records")
jsonl_bytes = "\n".join(
    json.dumps({k: _norm_json_val(v) for k, v in row.items()}, ensure_ascii=False)
    for row in records
).encode("utf-8")
st.download_button("⬇️ JSONL", data=jsonl_bytes, file_name=f"{base}.jsonl",
                   mime="application/json", use_container_width=True)

# XLSX
def _xlsx_bytes(df: pd.DataFrame) -> tuple[bytes | None, Exception | None]:
    buf = BytesIO()
    # 1) xlsxwriter
    try:
        with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
            df.to_excel(xw, index=False, sheet_name="forecast")
        return buf.getvalue(), None
    except ModuleNotFoundError as e1:
        # 2) openpyxl fallback
        try:
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as xw:
                df.to_excel(xw, index=False, sheet_name="forecast")
            return buf.getvalue(), None
        except ModuleNotFoundError as e2:
            return None, e2
    except Exception as e:
        return None, e

xlsx_blob, xerr = _xlsx_bytes(res.forecast)
if xlsx_blob is not None:
    st.download_button(
        "⬇️ XLSX",
        data=xlsx_blob,
        file_name=f"{base}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
else:
    st.caption(
        f"XLSX unavailable: {xerr}. "
        "Install one of: `pip install XlsxWriter` or `pip install openpyxl`."
    )

