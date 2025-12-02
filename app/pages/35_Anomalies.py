# app/pages/35_Anomalies.py
import os, re
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Anomalies • Affiliate Analytics", page_icon="📈", layout="wide")
st.title("Аномалии (EWMA / Z-score)")

# --- aliases & numeric coercion for metric/date ---
DATE_ALIASES = [
    "date", "dt", "day", "reporting_date", "report_date",
    "timestamp", "time", "event_time", "event_date"
]

_ALO = {
    "revenue":  ["revenue", "rev", "income", "sales", "turnover", "payout"],
    "spend":    ["spend", "cost", "amount_spent", "expenses"],
    "clicks":   ["clicks", "clk"],
    "impr":     ["impressions", "impr", "views"],
    "conv":     ["conversions", "purchases", "installs", "orders"],
}

def _resolve(df, aliases):
    low = {c.lower(): c for c in df.columns}
    for a in aliases:
        if a.lower() in low:
            return low[a.lower()]
    for a in aliases:
        for c in df.columns:
            if a.lower() in c.lower():
                return c
    return None

# ---------- robust numeric coercion ----------
_CURRENCY_RE = re.compile(r"[^\d.,\-+]")

def _clean_to_numeric(s: pd.Series) -> pd.Series:
    """
    Robust coercion for metrics:
    - numeric -> float
    - string -> strip currency/nbsp/thousands -> comma to dot -> to_numeric
    """
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)

    s = s.astype("string", copy=False).str.strip()
    s = s.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    s = s.map(lambda x: _CURRENCY_RE.sub("", x) if isinstance(x, str) else x)
    s = s.str.replace("\u00A0", "", regex=False).str.replace(" ", "", regex=False)
    s = s.str.replace(r"(?<=\d),(?=\d{3}(\D|$))", "", regex=True)  # 1,234 -> 1234
    s = s.str.replace(r"(?<=\d),(?=\d(\D|$))", ".", regex=True)    # 12,3 -> 12.3
    return pd.to_numeric(s, errors="coerce")

# ---------- load data ----------
@st.cache_data(show_spinner=False)
def _load_default():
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

st.sidebar.header("Источник данных")
uploaded = st.sidebar.file_uploader(
    "CSV (любые колонки; дату и метрику определим автоматически)",
    type=["csv"]
)
df = pd.read_csv(uploaded) if uploaded else _load_default()

if df is None or df.empty:
    st.info("Загрузите CSV или положите файл в `data/processed/metrics.csv` (или из списка в коде).")
    st.stop()

# ---------- resolve/construct date ----------
# 1) алиасы
date_col = _resolve(df, DATE_ALIASES)

# 2) эвристика: ищем столбец, который лучше всего парсится в дату
if not date_col:
    best_col, best_ok = None, -1
    for c in df.columns:
        s = pd.to_datetime(df[c], errors="coerce", utc=True)
        ok = s.notna().sum()
        if ok > best_ok:
            best_ok, best_col = ok, c if ok > 0 else None
    date_col = best_col

# 3) UI‑fallback: выбор вручную или синтетическая дата
if not date_col:
    st.warning("Не удалось найти колонку даты. Укажите её вручную или создайте синтетическую.")
    choose = st.selectbox("Колонка с датой", ["<синтетическая>"] + list(df.columns), index=0)
    if choose and choose != "<синтетическая>":
        date_col = choose
    else:
        start = st.date_input(
            "Дата старта для синтетической шкалы",
            value=pd.Timestamp.today().date() - pd.Timedelta(days=max(1, len(df)-1))
        )
        df["__synthetic_date__"] = pd.date_range(start=start, periods=len(df), freq="D")
        date_col = "__synthetic_date__"

# 4) суррогат-last resort: если пользователь проигнорировал селект, используем индекс как дату
if not date_col:
    st.info("Использую индекс как surrogate дату.")
    df = df.reset_index().rename(columns={"index": "date"})
    date_col = "date"

# нормализуем дату
df[date_col] = pd.to_datetime(df[date_col], errors="coerce", utc=True)
df = df.dropna(subset=[date_col]).sort_values(date_col)
if df.empty:
    st.error("После нормализации дат не осталось валидных строк. Проверьте выбранную колонку.")
    st.stop()

# ROI/Margin если есть revenue/cost
lmap = {c.lower(): c for c in df.columns}
if {"revenue", "cost"}.issubset(lmap.keys()):
    rev, cost = lmap["revenue"], lmap["cost"]
    r = _clean_to_numeric(df[rev])
    c = _clean_to_numeric(df[cost])
    df["ROI"] = np.where(c != 0, (r - c) / c, np.nan)
    df["Margin"] = np.where(r != 0, (r - c) / r, np.nan)

# кандидаты метрик (оставляем только те, где >=3 валидных чисел)
cands = [c for c in ["metric","ROI","Margin","revenue","cost","conversions","clicks","impressions","spend"] if c in df.columns]
numeric_candidates = []
for col in cands:
    if _clean_to_numeric(df[col]).notna().sum() >= 3:
        numeric_candidates.append(col)

metric = st.sidebar.selectbox("Метрика для поиска аномалий", options=numeric_candidates, index=0 if numeric_candidates else None)
if not metric:
    st.error("Нет подходящих числовых метрик. Проверь названия/содержимое колонок.")
    st.stop()

group_cols = [c for c in ["campaign","geo","source","account"] if c in df.columns]
group_by = st.sidebar.multiselect("Группировки (опционально)", group_cols, default=[c for c in ["campaign","geo"] if c in group_cols])

method = st.sidebar.radio("Метод", ["EWMA + Z-score", "Rolling Z-score"], index=0)
w = st.sidebar.slider("Окно (дней)", 3, 60, 14)
z_thr = st.sidebar.slider("Порог |Z-score|", 1.5, 5.0, 2.5, 0.1)
min_points = st.sidebar.slider("Мин. точек в ряду", 5, 120, 10)

# ---------- detection ----------
def detect_anomalies(frame: pd.DataFrame, value_col: str, window: int, z_threshold: float, method_name: str) -> pd.DataFrame:
    # авто‑выбор метрики, если пользователь указал несуществующую
    if value_col not in frame.columns:
        fallback = (_resolve(frame, _ALO["revenue"]) or
                    _resolve(frame, _ALO["spend"])   or
                    _resolve(frame, _ALO["clicks"])  or
                    _resolve(frame, _ALO["impr"])    or
                    _resolve(frame, _ALO["conv"]))
        if fallback:
            value_col = fallback

    # приведение к числовому виду
    y = _clean_to_numeric(frame[value_col])

    # если данных мало — возвращаем пустой результат
    if y.notna().sum() < max(3, int(window/2)):
        return pd.DataFrame(columns=[date_col, value_col, "expected", "zscore", "is_anomaly"])

    if method_name.startswith("EWMA"):
        mu = y.ewm(span=window, adjust=False).mean()
        sigma = (y - mu).ewm(span=window, adjust=False).std().replace(0, np.nan)
        z = (y - mu) / sigma
        expected = mu
    else:
        mu = y.rolling(window, min_periods=max(3, int(window/2))).mean()
        sigma = y.rolling(window, min_periods=max(3, int(window/2))).std(ddof=0).replace(0, np.nan)
        z = (y - mu) / sigma
        expected = mu

    out = frame[[date_col]].copy()
    out[value_col] = y.values
    out["expected"] = expected.values
    out["zscore"] = z.values
    out["is_anomaly"] = z.abs() >= z_threshold
    return out

if group_by:
    results = []
    for keys, chunk in df.groupby(group_by, dropna=False):
        if len(chunk) < min_points:
            continue
        det = detect_anomalies(chunk, metric, w, z_thr, method)
        for i, c in enumerate(group_by):
            det[c] = keys[i] if isinstance(keys, tuple) else keys
        results.append(det)
    if not results:
        st.warning("Недостаточно валидных значений после приведения. Попробуйте другое окно/метрику.")
        st.stop()
    res = pd.concat(results, ignore_index=True)
else:
    if len(df) < min_points:
        st.warning("Недостаточно точек для расчёта. Добавьте данных или снизьте порог.")
        st.stop()
    res = detect_anomalies(df, metric, w, z_thr, method)

# ---------- report ----------
st.subheader("Результаты")
col1, col2 = st.columns([2,1])

with col1:
    import altair as alt
    data_plot = res.rename(columns={date_col: "date"})
    base = alt.Chart(data_plot).encode(
        x=alt.X("date:T", title="Дата")
    )

    line = base.mark_line().encode(
        y=alt.Y(f"{metric}:Q", title=metric)
    )

    exp_line = base.mark_line(strokeDash=[4, 3]).encode(
        y=alt.Y("expected:Q", title="EWMA")
    )

    points = base.mark_point(size=60, filled=True).encode(
        y=alt.Y(f"{metric}:Q", title=metric),
        color=alt.condition("datum.is_anomaly", alt.value("red"), alt.value("steelblue")),
        tooltip=[
            alt.Tooltip("date:T", title="Дата"),
            alt.Tooltip(f"{metric}:Q", title="Значение"),
            alt.Tooltip("expected:Q", title="EWMA"),
            alt.Tooltip("zscore:Q", title="Z‑score"),
            *[alt.Tooltip(f"{c}:N", title=c) for c in group_by],
        ],
    )

    chart = (line + exp_line + points).properties(height=420).interactive()
    st.altair_chart(chart, use_container_width=True)

with col2:
    st.caption("Параметры")
    st.metric("Метод", method)
    st.metric("Окно", w)
    st.metric("|Z|-порог", f"{z_thr:.1f}")

st.divider()
st.subheader("Таблица аномалий")
anoms = res[res["is_anomaly"]].copy()
if not anoms.empty:
    anoms["deviation"] = anoms[metric] - anoms["expected"]
    anoms["deviation_pct"] = np.where(anoms["expected"] != 0, 100*(anoms["deviation"]/anoms["expected"]), np.nan)
    anoms = anoms.sort_values("zscore", key=lambda s: s.abs(), ascending=False)

st.dataframe(anoms.reset_index(drop=True), use_container_width=True)

if anoms.empty:
    st.success("Аномалий не найдено по текущим настройкам.")
else:
    st.subheader("Почему сигнал?")
    bullets = []
    for _, r in anoms.iterrows():
        arrow = "↑" if r["deviation"] > 0 else "↓"
        bullets.append(
            f"- {r['date'].date()}: {metric} {arrow} {r[metric]:.2f} vs ожид. {r['expected']:.2f} "
            f"({r['deviation']:+.2f}, {r['deviation_pct']:.1f}%), |Z|={abs(r['zscore']):.2f}"
        )
    st.markdown("\n".join(bullets))
