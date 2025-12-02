# pages/20_Data_quality.py — self-contained Data Quality page
import pathlib
import pandas as pd
import numpy as np
import streamlit as st

# Idempotent page config
if not getattr(st, "_aaa_dq_spc", False):
    st.set_page_config(page_title="Data Quality", layout="wide")
    st._aaa_dq_spc = True  # type: ignore

st.title("Data Quality")

# --- Config / constants ------------------------------------------------------
# Expected unified schema (from project contract v1)
REQUIRED = [
    "date", "source", "campaign", "adset", "creative_id",
    "geo", "impressions", "clicks", "spend", "conversions", "revenue"
]
OPTIONAL = [
    "ad_name", "placement", "device", "os", "language",
    "deposits", "withdrawals", "balance", "win", "loss", "currency"
]

# Path to unified parquet (same convention as Forecast page)
root = pathlib.Path(__file__).resolve().parents[2]
unified_path = root / "data" / "final" / "unified.parquet"

# --- Load data ---------------------------------------------------------------
if not unified_path.exists():
    st.info(
        "Unified датасет не найден. Сначала загрузите данные и соберите `data/final/unified.parquet` "
        "на Overview/Upload (или используйте демо)."
    )
    st.stop()

try:
    df = pd.read_parquet(unified_path)
except Exception as e:
    st.error(f"Не удалось прочитать unified.parquet: {e}")
    st.stop()

st.caption(f"Файл: `{unified_path}` · Строк: **{len(df):,}** · Колонок: **{len(df.columns)}**")

# --- Schema checks -----------------------------------------------------------
st.subheader("Schema checks")

cols_lower = {c.lower(): c for c in df.columns}  # map lower->original for tolerance
present_req = [c for c in REQUIRED if c in cols_lower]
missing_req = [c for c in REQUIRED if c not in cols_lower]
present_opt = [c for c in OPTIONAL if c in cols_lower]

c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Required present", f"{len(present_req)}/{len(REQUIRED)}")
with c2:
    st.metric("Optional present", f"{len(present_opt)}/{len(OPTIONAL)}")
with c3:
    st.metric("Total columns", f"{len(df.columns)}")

if missing_req:
    st.error("Отсутствуют обязательные поля: " + ", ".join(missing_req))
else:
    st.success("Все обязательные поля на месте.")

# Show dtypes
st.markdown("**Column dtypes**")
st.dataframe(
    pd.DataFrame({"column": df.columns, "dtype": [str(t) for t in df.dtypes]}),
    use_container_width=True, hide_index=True
)

# --- Missing values ----------------------------------------------------------
st.subheader("Missing values")
na = df.isna().sum().sort_values(ascending=False)
if na.max() == 0:
    st.success("Пропусков нет.")
else:
    st.dataframe(
        na.to_frame("missing_count").query("missing_count > 0"),
        use_container_width=True
    )

# --- Basic stats (numeric only) ---------------------------------------------
st.subheader("Basic stats (numeric)")
num = df.select_dtypes(include=["number"])
if num.empty:
    st.info("Нет числовых колонок для describe().")
else:
    st.dataframe(num.describe().T, use_container_width=True)

# --- Duplicates --------------------------------------------------------------
st.subheader("Duplicates")
dup_count = int(df.duplicated().sum())
if dup_count == 0:
    st.success("Полных дубликатов строк не обнаружено.")
else:
    st.warning(f"Найдено дубликатов: **{dup_count:,}**")
    with st.expander("Показать первые 50 дубликатов"):
        st.dataframe(df[df.duplicated()].head(50), use_container_width=True)

# --- Lightweight outlier scan (z-score) -------------------------------------
st.subheader("Outlier scan (z-score, preview)")
# Choose a few common metric columns if they exist
metric_candidates = ["revenue", "conversions", "clicks", "impressions", "spend"]
metric_cols = [cols_lower[m] for m in metric_candidates if m in cols_lower]

def zflag(s: pd.Series, z=4.0) -> pd.Series:
    """Flag extreme values by absolute z-score."""
    x = pd.to_numeric(s, errors="coerce")
    mu, sd = x.mean(), x.std(ddof=0)
    if sd == 0 or np.isnan(sd):
        return pd.Series(False, index=s.index)
    return (np.abs((x - mu) / sd) > z)

if metric_cols:
    out_flags = {}
    for col in metric_cols:
        out_flags[col] = zflag(df[col])
    any_out = pd.DataFrame(out_flags).any(axis=1)
    outliers = df[any_out]
    st.caption("порог |z| > 4; эвристика, не контроль качества модели.")
    if outliers.empty:
        st.success("Подозрительных выбросов не найдено по ключевым метрикам.")
    else:
        st.warning(f"Подозрительные строки: **{len(outliers):,}** (показаны первые 100)")
        st.dataframe(outliers.head(100), use_container_width=True)
else:
    st.info("Нет стандартных метрик (revenue/clicks/conversions/impressions/spend) для поиска выбросов.")

# --- Date sanity -------------------------------------------------------------
st.subheader("Date sanity")
date_col = cols_lower.get("date")
if date_col and date_col in df.columns:
    # Check parse rate and range
    parsed = pd.to_datetime(df[date_col], errors="coerce", utc=True)
    bad = parsed.isna().sum()
    st.write(f"Нераспознанных дат: **{bad:,}**")
    if bad < len(parsed):
        st.write(f"Диапазон: **{parsed.min()}** → **{parsed.max()}**")
        if parsed.is_monotonic_increasing is False:
            st.info("Даты не отсортированы. Это не ошибка, но может влиять на визуализации/прогноз.")
else:
    st.info("Колонка 'date' отсутствует — пропускаем проверки дат.")

st.divider()
st.caption("DQ v1 · схема/пропуски/дубликаты/эвристика выбросов. Дальше добавим валидацию типов и авто-фиксы (forward-fill дат и т.п.).")
