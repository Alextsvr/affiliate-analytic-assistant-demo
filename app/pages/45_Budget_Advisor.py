import os, re
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Budget Advisor • Affiliate Analytics", page_icon="🧮", layout="wide")
st.title("🧮 Советник по бюджету")

# ---- dataset loader (no upload here) ----
def _load_df_for_ba() -> pd.DataFrame | None:
    # 1) из Overview (session)
    df = st.session_state.get("df")
    if isinstance(df, pd.DataFrame) and not df.empty:
        return df

    # 2) локальный кэш между страницами
    try:
        if os.path.exists("cache/last_upload.parquet"):
            import io, pyarrow.parquet as pq  # optional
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

    # 3) офлайн-файлы на всякий случай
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

# ---------- utils ----------
_CURRENCY_RE = re.compile(r"[^\d.,\-+]")

def to_num(s: pd.Series) -> pd.Series:
    """Число из «грязных» строк: валюта/пробелы/тысячные/запятая."""
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    s = s.astype("string").str.strip()
    s = s.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    s = s.map(lambda x: _CURRENCY_RE.sub("", x) if isinstance(x, str) else x)
    s = s.str.replace("\u00A0", "", regex=False).str.replace(" ", "", regex=False)
    s = s.str.replace(r"(?<=\d),(?=\d{3}(\D|$))", "", regex=True)   # 1,234.56 -> 1234.56
    s = s.str.replace(r"(?<=\d),(?=\d(\D|$))", ".", regex=True)     # 12,3 -> 12.3
    return pd.to_numeric(s, errors="coerce")

def resolve_col(df: pd.DataFrame, aliases: list[str]) -> str | None:
    """Найти колонку по алиасам (case-insensitive), сначала точное, потом contains."""
    low = {c.lower(): c for c in df.columns}
    for a in aliases:
        if a.lower() in low:
            return low[a.lower()]
    for a in aliases:
        for c in df.columns:
            if a.lower() in c.lower():
                return c
    return None

# ---------- data load ----------
st.sidebar.header("Источник данных")
df_loaded = _load_df_for_ba()
if df_loaded is None or df_loaded.empty:
    st.info("Загрузите данные на странице **Overview** — BA читает текущий датасет из общего кэша.")
    st.stop()

df = df_loaded.copy()
st.sidebar.caption(f"Rows: {len(df):,} · Cols: {len(df.columns)}")

# ---------- adaptive schema (aliases) ----------
ALIASES = {
    "campaign": ["campaign", "campaign_name", "adset", "adset_name", "ad_name", "campaign_id"],
    "geo":      ["geo", "country", "country_code", "location", "region"],
    "cost":     ["cost", "spend", "amount_spent", "expenses", "ad_cost", "money_spent"],
    "revenue":  ["revenue", "rev", "income", "payout", "sales", "turnover"],
}
C    = resolve_col(df, ALIASES["campaign"])
G    = resolve_col(df, ALIASES["geo"])
COST = resolve_col(df, ALIASES["cost"])
REV  = resolve_col(df, ALIASES["revenue"])

missing = []
if C is None:    missing.append("campaign")
if G is None:    missing.append("geo")
if COST is None: missing.append("cost/spend")
if REV is None:  missing.append("revenue")
if missing:
    st.error("Нет обязательных колонок: " + ", ".join(missing))
    st.stop()

remaps = []
for logical, col in [("campaign", C), ("geo", G), ("cost", COST), ("revenue", REV)]:
    if logical.lower() != col.lower():
        remaps.append(f"{logical}→{col}")
if remaps:
    st.caption("Auto-mapping: " + ", ".join(remaps))

# ---------- normalize ----------
df[COST] = to_num(df[COST])
df[REV]  = to_num(df[REV])
df = df.dropna(subset=[COST, REV])
if df.empty:
    st.error("После приведения типов нет валидных строк по cost/revenue.")
    st.stop()

df["ROI"] = np.where(df[COST] != 0, (df[REV] - df[COST]) / df[COST], np.nan)

# ---------- controls ----------
st.sidebar.header("Параметры")
target      = st.sidebar.selectbox("Целевая метрика для перераспределения", ["ROI", "revenue"], index=0)
floor_roi   = st.sidebar.number_input("Минимальный ROI для увеличения бюджета", value=0.10, step=0.05, format="%.2f")
cut_roi     = st.sidebar.number_input("Порог ROI для сокращения бюджета",   value=-0.10, step=0.05, format="%.2f")
shift_pct   = st.sidebar.slider("Доля общего бюджета на перераспределение", 0, 50, 15)
min_budget  = st.sidebar.number_input("Мин. бюджет кампании после сокращения", value=20.0, step=5.0)
cap_pct     = st.sidebar.slider("CAP на победителя (от его текущего бюджета)", 0, 200, 50,
                                help="Сколько максимум можно ДОдать одному победителю, % от его текущих затрат.")
fair_geo    = st.sidebar.checkbox("Fair-share внутри GEO (не переводить деньги между GEO)", value=False)

# ---------- aggregate (campaign, geo) ----------
g = df.groupby([C, G], dropna=False).agg(
    cost_sum=(COST, "sum"),
    rev_sum=(REV,  "sum"),
    roi=("ROI", "mean"),
).reset_index()

g["cost_sum"] = to_num(g["cost_sum"]).fillna(0.0)
g["rev_sum"]  = to_num(g["rev_sum"]).fillna(0.0)

total_cost = float(g["cost_sum"].sum())
if total_cost <= 0:
    st.error("Суммарные затраты равны 0 — нечего перераспределять.")
    st.stop()

global_pool = max(0.0, total_cost * (shift_pct / 100.0))

# ---------- winners & losers ----------
winners = g[(g["roi"].notna()) & (g["roi"] >= floor_roi)].copy()
losers  = g[(g["roi"].notna()) & (g["roi"] <= cut_roi)].copy()

if target == "revenue":
    winners["efficiency"] = winners["rev_sum"] / winners["cost_sum"].replace(0, np.nan)  # rev per cost
else:
    winners["efficiency"] = winners["roi"]

winners["score"] = winners["efficiency"].clip(lower=0)
winners = winners.sort_values("score", ascending=False)
losers  = losers.sort_values("roi", ascending=True)

# ---------- helpers: allocation with caps ----------
def allocate_with_caps(winners_df: pd.DataFrame, pool_amount: float, cap_pct_local: float) -> pd.DataFrame:
    """Раздаём pool пропорционально score c учётом cap на победителя."""
    if pool_amount <= 0 or winners_df.empty:
        return pd.DataFrame(columns=[C, G, "give", "roi", "eff"])

    winners_df = winners_df.copy()
    winners_df["cap_abs"] = (cap_pct_local / 100.0) * winners_df["cost_sum"].astype(float)
    winners_df["give"] = 0.0

    base = winners_df["score"].to_numpy(dtype=float)
    if not np.isfinite(base).any() or base.sum() <= 0:
        base = np.ones(len(winners_df), dtype=float)

    remain = float(pool_amount)
    for _ in range(10):  # обычно 1–2 итерации
        mask = winners_df["give"] < winners_df["cap_abs"] - 1e-9
        if not mask.any() or remain <= 1e-9:
            break
        idx = np.where(mask)[0]
        w = base[idx]; w = w / w.sum()
        ideal = w * remain
        room = (winners_df.loc[mask, "cap_abs"] - winners_df.loc[mask, "give"]).to_numpy()
        add = np.minimum(ideal, room)
        winners_df.loc[mask, "give"] += add
        remain -= float(add.sum())

    out = winners_df.loc[winners_df["give"] > 0, [C, G, "give", "roi", "efficiency"]].rename(columns={"efficiency": "eff"})
    return out.reset_index(drop=True)

def take_from_losers(losers_df: pd.DataFrame, pool_amount: float, min_budget_local: float) -> pd.DataFrame:
    """Снимаем бюджет с лузеров, не опуская ниже min_budget."""
    remaining = float(pool_amount)
    rows = []
    for _, r in losers_df.iterrows():
        if remaining <= 0:
            break
        free = max(0.0, float(r["cost_sum"]) - float(min_budget_local))
        take = min(remaining, free)
        if take > 0:
            rows.append({C: r[C], G: r[G], "take": float(take), "roi": float(r["roi"])})
            remaining -= take
    return pd.DataFrame(rows), float(pool_amount - remaining)

# ---------- main allocation ----------
if not fair_geo:
    take_df, taken_total = take_from_losers(losers, global_pool, min_budget)
    give_df = allocate_with_caps(winners, taken_total, cap_pct)
else:
    take_parts, give_parts = [], []
    for geo, losers_geo in losers.groupby(G, dropna=False):
        max_take_geo = float((losers_geo["cost_sum"] - float(min_budget)).clip(lower=0).sum())
        if max_take_geo <= 0:
            continue
        free_total = float((losers["cost_sum"] - float(min_budget)).clip(lower=0).sum()) or 1.0
        pool_geo = global_pool * (max_take_geo / free_total)

        take_geo, taken_geo = take_from_losers(losers_geo, pool_geo, min_budget)
        take_parts.append(take_geo)

        winners_geo = winners[winners[G].astype(object).astype(str) == str(geo)]
        if not winners_geo.empty and taken_geo > 0:
            give_geo = allocate_with_caps(winners_geo, taken_geo, cap_pct)
            give_parts.append(give_geo)

    take_df = pd.concat(take_parts, ignore_index=True) if take_parts else pd.DataFrame(columns=[C, G, "take", "roi"])
    give_df = pd.concat(give_parts, ignore_index=True) if give_parts else pd.DataFrame(columns=[C, G, "give", "roi", "eff"])

# синхронизация сумм (страховочный фикс округлений)
taken_total = float(take_df["take"].sum() if not take_df.empty else 0.0)
given_total = float(give_df["give"].sum() if not give_df.empty else 0.0)
drift = taken_total - given_total
if abs(drift) >= 0.01 and not give_df.empty:
    ix = give_df["give"].idxmax()
    give_df.loc[ix, "give"] = max(0.0, give_df.loc[ix, "give"] + np.sign(drift) * 0.01)

# ---------- expected effect ----------
def expected_gain(row):
    if target == "revenue":
        eff = row.get("eff", np.nan)
        return float(row["give"] * eff) if np.isfinite(eff) else np.nan
    else:
        roi = row.get("roi", np.nan)
        return float(row["give"] * max(roi, 0.0))

if not give_df.empty:
    give_df["expected_delta_revenue"] = give_df.apply(expected_gain, axis=1)
    give_df["why"] = give_df.apply(
        lambda r: (f"ROI={r['roi']:.2f} ≥ floor({floor_roi:.2f}) → высокий потенциал"
                   if target == "ROI"
                   else f"rev/cost≈{r.get('eff', np.nan):.2f} → высокая маржинальная эффективность"),
        axis=1
    )

if not take_df.empty:
    take_df["why"] = take_df.apply(
        lambda r: f"ROI={r['roi']:.2f} ≤ cut({cut_roi:.2f}) → низкая эффективность",
        axis=1
    )

# ---------- UI ----------
st.subheader("Итоговые предложения")

def _style_take(df: pd.DataFrame):
    sty = df.style
    if "take" in df.columns:
        sty = sty.applymap(lambda v: "background-color: rgba(220,20,60,0.15);" if v > 0 else "", subset=["take"])
    if "roi" in df.columns:
        sty = sty.format({"roi": lambda x: f"{x:.2f}" if pd.notna(x) else "—"})
    if "take" in df.columns:
        sty = sty.format({"take": lambda x: f"{x:,.2f}" if pd.notna(x) else "—"})
    return sty

def _style_give(df: pd.DataFrame):
    sty = df.style
    if "give" in df.columns:
        sty = sty.applymap(lambda v: "background-color: rgba(0,128,0,0.15);" if v > 0 else "", subset=["give"])
    if "roi" in df.columns:
        sty = sty.format({"roi": lambda x: f"{x:.2f}" if pd.notna(x) else "—"})
    if "eff" in df.columns:
        sty = sty.format({"eff": lambda x: f"{x:.2f}" if pd.notna(x) else "—"})
    if "give" in df.columns:
        sty = sty.format({"give": lambda x: f"{x:,.2f}" if pd.notna(x) else "—"})
    if "expected_delta_revenue" in df.columns:
        sty = sty.format({"expected_delta_revenue": lambda x: f"{x:,.2f}" if pd.notna(x) else "—"})
    return sty

left, right = st.columns(2)
with left:
    st.markdown("**Сократить бюджет** (низкий ROI)")
    if not take_df.empty:
        st.dataframe(_style_take(take_df[[C, G, "take", "roi", "why"]]), use_container_width=True, hide_index=True)
    else:
        st.dataframe(pd.DataFrame({"status": ["— Нет кандидатов."]}), use_container_width=True, hide_index=True)

with right:
    st.markdown("**Увеличить бюджет** (высокий потенциал)")
    if not give_df.empty:
        st.dataframe(_style_give(give_df[[C, G, "give", "roi", "eff", "expected_delta_revenue", "why"]]),
                     use_container_width=True, hide_index=True)
    else:
        st.dataframe(pd.DataFrame({"status": ["— Нет кандидатов."]}), use_container_width=True, hide_index=True)
st.caption("🟩 столбец GIVE — куда добавляем бюджет · 🟥 столбец TAKE — откуда срезаем бюджет (низкий ROI)")

# ---------- export ----------
def _csv_bytes(df_: pd.DataFrame) -> bytes:
    return df_.to_csv(index=False).encode("utf-8")

# Имя файлов: budget__run-<id>__mode-<mode>__<start>__<end>__{cut|add|summary}.csv
try:
    from app.ui_main import get_run_id as _get_run
    run_id = f"run-{_get_run()}"
except Exception:
    run_id = "run-unknown"
mode = st.session_state.get("mode", "Test")

def _date_range_for(df_any: pd.DataFrame):
    if isinstance(df_any, pd.DataFrame) and "date" in df_any.columns:
        s = pd.to_datetime(df_any["date"], errors="coerce").dropna()
        if not s.empty:
            return s.min().date().isoformat(), s.max().date().isoformat()
    return "na", "na"

start_str, end_str = _date_range_for(df)
base = f"budget__{run_id}__mode-{mode}__{start_str}__{end_str}"

col1, col2, col3 = st.columns(3)
with col1:
    if not take_df.empty:
        st.download_button("⬇️ Export CUT (CSV)", _csv_bytes(take_df), f"{base}__cut.csv", "text/csv", use_container_width=True)
with col2:
    if not give_df.empty:
        st.download_button("⬇️ Export ADD (CSV)", _csv_bytes(give_df), f"{base}__add.csv", "text/csv", use_container_width=True)
with col3:
    if not take_df.empty or not give_df.empty:
        summary = pd.DataFrame({
            "pool_global": [global_pool],
            "taken": [float(take_df["take"].sum() if not take_df.empty else 0.0)],
            "given": [float(give_df["give"].sum() if not give_df.empty else 0.0)],
            "target": [target],
            "floor_roi": [floor_roi],
            "cut_roi": [cut_roi],
            "min_budget": [min_budget],
            "cap_pct": [cap_pct],
            "fair_share_geo": [fair_geo],
        })
        st.download_button("⬇️ Export SUMMARY (CSV)", _csv_bytes(summary), f"{base}__summary.csv",
                           "text/csv", use_container_width=True)
