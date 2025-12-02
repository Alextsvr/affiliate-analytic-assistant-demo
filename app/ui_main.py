# app/ui_main.py — main UI rendering
from datetime import date
from io import BytesIO
import pandas as pd
import streamlit as st

# === Global page setup ===
st.set_page_config(
    page_title="Affiliate Analytics Assistant — Alpha",
    layout="wide",
    initial_sidebar_state="expanded",
)

# небольшой «скелет», чтобы страница не была пустой даже до роутинга
with st.sidebar:
    st.caption("ui main")


st.set_page_config(page_title="Affiliate Analytics Assistant", layout="wide")

VERSION = "AAA Alpha 0.2.8.10"

# Optional imports guarded for offline/demo mode
try:
    from core.logging.run_context import get_run_id, utc_ts, log_event
except Exception:
    def get_run_id(): return "dev-run"
    def utc_ts(): return "0000-00-00T00:00:00Z"
    def log_event(*_a, **_k): pass


try:
    # Optional rules-based analyzer (может отсутствовать в офлайн-демо)
    from app.services.analyze import analyze  # noqa: F401
except Exception:
    analyze = None


# ---------- helpers ----------
def _coerce_num(series) -> pd.Series:
    """Coerce series to numeric safely, NaNs -> 0."""
    return pd.to_numeric(series, errors="coerce").fillna(0)

def _fmt_num(x, nd=2):
    try:
        v = float(x)
        return f"{v:,.{nd}f}"
    except Exception:
        return str(x)

def _parse_multi(text: str) -> list[str]:
    """Split comma-separated user input, strip, keep non-empty."""
    if not text:
        return []
    return [t.strip() for t in text.split(",") if t.strip()]

def _contains_ci(series: pd.Series, needles: list[str]) -> pd.Series:
    """Case-insensitive 'contains any' mask for strings."""
    if not needles:
        return pd.Series([True] * len(series), index=series.index)
    s = series.fillna("").astype(str).str.lower()
    mask = pd.Series([False] * len(series), index=series.index)
    for n in needles:
        mask = mask | s.str.contains(n.lower(), na=False)
    return mask

def _apply_filters(df: pd.DataFrame, f: dict) -> pd.DataFrame:
    """Apply sidebar filters to df; best-effort and tolerant to missing cols."""
    if df is None or df.empty:
        return df
    out = df.copy()

    # Date range
    if "date" in out.columns:
        try:
            d = pd.to_datetime(out["date"], errors="coerce")
            mask = (d >= pd.to_datetime(f["start"])) & (d <= pd.to_datetime(f["end"]))
            out = out[mask]
        except Exception:
            pass

    # Text filters (contains, case-insensitive)
    geo_list = _parse_multi(f.get("geo", ""))
    if "geo" in out.columns and geo_list:
        out = out[_contains_ci(out["geo"], geo_list)]

    if "source" in out.columns and f.get("source"):
        out = out[_contains_ci(out["source"], [f["source"]])]

    if "campaign" in out.columns and f.get("campaign"):
        out = out[_contains_ci(out["campaign"], [f["campaign"]])]

    if "creative_id" in out.columns and f.get("creative"):
        out = out[_contains_ci(out["creative_id"], [f["creative"]])]

    return out

@st.cache_data(show_spinner=False)
def _init_state():
    """Create initial state once per session."""
    return {"df": None, "mode": st.session_state.get("mode", "Test")}

# ---------- adaptive schema (aliases) ----------
_ALIASES = {
    "date": ["date", "dt", "day", "reporting_date", "report_date", "timestamp", "time", "event_time", "event_date"],
    "source":      ["source", "traffic_source", "channel"],
    "campaign":    ["campaign", "campaign_name", "campaignid", "campaign_id"],
    "adset":       ["adset", "adgroup", "adset_name", "adgroup_name"],
    "creative_id": ["creative_id", "ad_id", "creative", "adid"],
    "geo":         ["geo", "country", "country_code", "location", "region"],
    "device":      ["device", "platform", "os"],
    "impressions": ["impressions", "impr", "views"],
    "clicks":      ["clicks", "click", "clk"],
    "spend":       ["spend", "cost", "amount_spent", "expenses", "money_spent"],
    "conversions": ["conversions", "purchases", "installs", "orders"],
    "revenue":     ["revenue", "rev", "income", "turnover", "sales", "payout"],
}

def _resolve_col(df: pd.DataFrame, aliases: list[str]) -> str | None:
    low = {c.lower(): c for c in df.columns}
    for a in aliases:
        if a.lower() in low:
            return low[a.lower()]
    # мягкий contains‑поиск
    for a in aliases:
        for c in df.columns:
            if a.lower() in c.lower():
                return c
    return None

def _auto_map_unified(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Вернёт (df_renamed, remap_notes). Ничего не ломает, только дополняет/переименовывает при нахождении алиаса."""
    if df is None or df.empty:
        return df, []
    df = df.copy()
    notes = []
    # 1) Переименовать найденные поля
    for uni, aliases in _ALIASES.items():
        col = _resolve_col(df, aliases)
        if col and col != uni and uni not in df.columns:
            df.rename(columns={col: uni}, inplace=True)
            notes.append(f"{uni}←{col}")
    # 2) Базовая числовая очистка для метрик
    for num_col in ["impressions", "clicks", "conversions", "spend", "revenue"]:
        if num_col in df.columns:
            s = df[num_col]
            if not pd.api.types.is_numeric_dtype(s):
                s = s.astype("string").str.strip()
                s = s.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
                s = s.str.replace(r"[^\d.,\-+]", "", regex=True)
                s = s.str.replace("\u00A0", "", regex=False).str.replace(" ", "", regex=False)
                s = s.str.replace(r"(?<=\d),(?=\d{3}(\D|$))", "", regex=True)
                s = s.str.replace(r"(?<=\d),(?=\d(\D|$))", ".", regex=True)
                df[num_col] = pd.to_numeric(s, errors="coerce")
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce")
    return df, notes

# ---------- UI parts ----------
def _sidebar(state: dict):
    """Render global filters + data uploader; mutate state in-place."""
    with st.sidebar:
        st.subheader("Global Filters")
        col1, col2 = st.columns(2)
        start = col1.date_input("Start", value=date.today().replace(day=1))
        end = col2.date_input("End", value=date.today())
        geo = st.text_input("GEO (comma-separated)")
        source = st.text_input("Source")
        campaign = st.text_input("Campaign")
        creative = st.text_input("Creative ID")

        # Persist mode in session_state as well
        state["mode"] = st.radio("Mode", ["Test", "Prod"], index=0, horizontal=True, key="mode")

        st.divider()
        st.caption("Upload Data")
        uploaded = st.file_uploader("CSV or Parquet", type=["csv", "parquet"], accept_multiple_files=False)
        if uploaded is not None:
            try:
                if uploaded.name.lower().endswith(".csv"):
                    df = pd.read_csv(uploaded)
                else:
                    import io
                    import pyarrow.parquet as pq
                    table = pq.read_table(io.BytesIO(uploaded.read()))
                    df = table.to_pandas()

                # авто‑маппинг к единой схеме + числовая очистка
                df_mapped, remaps = _auto_map_unified(df)
                state["df"] = df_mapped

                st.session_state["df"] = df_mapped  # сделать датасет доступным на других страницах

                # сохранить в локальный кэш: сначала пробуем Parquet, затем CSV
                from pathlib import Path
                Path("cache").mkdir(exist_ok=True)
                _saved = False
                try:
                    df_mapped.to_parquet("cache/last_upload.parquet", index=False)
                    _saved = True
                except Exception:
                    pass
                if not _saved:
                    try:
                        df_mapped.to_csv("cache/last_upload.csv", index=False, encoding="utf-8")
                        _saved = True
                    except Exception:
                        pass

                try:
                    COUNTERS.add("uploaded_rows", len(df_mapped))
                except Exception:
                    pass

                ok_msg = f"Loaded {len(df_mapped):,} rows from {uploaded.name}"
                if remaps:
                    ok_msg += " · auto‑mapping: " + ", ".join(remaps[:6]) + ("..." if len(remaps) > 6 else "")
                st.success(ok_msg)
                log_event(
                    "file_loaded",
                    page="overview",
                    file=uploaded.name,
                    rows=int(len(df_mapped)),
                    cols=int(len(df_mapped.columns)),
                    remaps=remaps[:12]
                )

            except Exception as e:
                st.error(f"Failed to load file: {e}")

    # Return filters in case you’ll need them later
    return {
        "start": start, "end": end, "geo": geo,
        "source": source, "campaign": campaign, "creative": creative,
    }

def _header():
    """Top banner with version, mode and run id."""
    mode = st.session_state.get("mode", "Test")
    st.markdown(f"**{VERSION}** · mode **{mode}** · run_id `{get_run_id()}` · {utc_ts()}")

def _metrics(df: pd.DataFrame):
    """Show basic KPI metrics, robust to missing columns/NaN."""
    import numpy as np

    def _safe_sum(series: pd.Series) -> float:
        s = pd.to_numeric(series, errors="coerce")
        # min_count=1 вернёт NaN если нет ни одного валидного числа
        val = s.sum(min_count=1)
        return 0.0 if pd.isna(val) else float(val)

    cols = st.columns(4)

    impressions = _safe_sum(df.get("impressions", pd.Series(dtype=float)))
    clicks      = _safe_sum(df.get("clicks",      pd.Series(dtype=float)))
    spend       = _safe_sum(df.get("spend",       pd.Series(dtype=float)))
    revenue     = _safe_sum(df.get("revenue",     pd.Series(dtype=float)))

    with cols[0]:
        st.metric("Impressions", f"{int(impressions):,}")
    with cols[1]:
        st.metric("Clicks", f"{int(clicks):,}")
    with cols[2]:
        st.metric("Spend", _fmt_num(spend))
    with cols[3]:
        st.metric("Revenue", _fmt_num(revenue))


def _data_quality_block(df: pd.DataFrame):
    """Check schema, missing values and render a simple quality score."""
    st.subheader("Data Quality")
    if df is None or df.empty:
        st.caption("Load data to assess quality.")
        return

    required = [
        "date","source","campaign","adset","creative_id","geo",
        "impressions","clicks","spend","conversions","revenue",
    ]

    issues = []
    score = 100

    # 1) Required columns
    for col in required:
        if col not in df.columns:
            issues.append({"column": col, "issue": "missing required"})
            score -= 10

    # 2) Nulls per column
    null_counts = df.isna().sum()
    for col, n in null_counts.items():
        if n > 0:
            issues.append({"column": col, "issue": f"{int(n)} nulls"})
            score -= min(10, 2 + int(n > 0))

    # 3) Basic type checks
    if "date" in df.columns:
        try:
            pd.to_datetime(df["date"])
        except Exception:
            issues.append({"column": "date", "issue": "invalid datetime"})
            score -= 10

    for col in ["impressions","clicks","spend","conversions","revenue"]:
        if col in df.columns:
            try:
                pd.to_numeric(df[col], errors="raise")
            except Exception:
                issues.append({"column": col, "issue": "non-numeric values"})
                score -= 6

    score = max(0, min(100, score))

    # Badge
    if score >= 80:
        st.success(f"Quality Score: {score}/100")
    elif score >= 50:
        st.warning(f"Quality Score: {score}/100")
    else:
        st.error(f"Quality Score: {score}/100")

    # Problems table (if any)
    if issues:
        st.dataframe(pd.DataFrame(issues), use_container_width=True)
    else:
        st.caption("No major issues detected.")

def _export_block(df: pd.DataFrame, *, filename_prefix: str = "AAA_filtered"):
    """Render export buttons for current (filtered) dataset.
    Имя: <prefix>__run-<id>__mode-<mode>__<start>__<end>.<ext>
    JSONL — безопасная сериализация дат/NumPy; XLSX — xlsxwriter→openpyxl.
    """
    import json
    import numpy as np
    from datetime import datetime, date as _date
    from io import BytesIO

    st.subheader("Export")
    if df is None or df.empty:
        st.caption("Load and/or filter data to enable export.")
        return

    # контекст
    run_id = "run-" + str(get_run_id())
    mode = str(st.session_state.get("mode", "Test"))

    # диапазон дат
    def _pick_date(col: str, func):
        if col in df.columns:
            s = pd.to_datetime(df[col], errors="coerce").dropna()
            if not s.empty:
                return func(s).date().isoformat()
        return None

    start_str = _pick_date("date", pd.Series.min) or "na"
    end_str   = _pick_date("date", pd.Series.max) or "na"
    base = f"{filename_prefix}__{run_id}__mode-{mode}__{start_str}__{end_str}"

    col1, col2, col3 = st.columns(3)

    # CSV
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    with col1:
        st.download_button("⬇️ CSV", data=csv_bytes, file_name=f"{base}.csv",
                           mime="text/csv", use_container_width=True)
    log_event("export", page="overview", kind="csv", rows=int(len(df)))

    # JSONL — безопасная сериализация
    def _norm_json_val(v):
        if isinstance(v, (pd.Timestamp, datetime, _date)):
            try:
                return pd.to_datetime(v).to_pydatetime().isoformat()
            except Exception:
                return str(v)
        if isinstance(v, (np.integer,)):
            return int(v)
        if isinstance(v, (np.floating,)):
            return None if (np.isnan(v) or np.isinf(v)) else float(v)
        if isinstance(v, (np.bool_,)):
            return bool(v)
        return v

    records = df.to_dict(orient="records")
    jsonl_bytes = "\n".join(
        json.dumps({k: _norm_json_val(v) for k, v in row.items()}, ensure_ascii=False)
        for row in records
    ).encode("utf-8")
    with col2:
        st.download_button("⬇️ JSONL", data=jsonl_bytes, file_name=f"{base}.jsonl",
                           mime="application/json", use_container_width=True)

    # XLSX — xlsxwriter → openpyxl fallback
    def _xlsx_bytes(dfx: pd.DataFrame) -> tuple[bytes | None, Exception | None]:
        try:
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
                dfx.to_excel(xw, index=False, sheet_name="data")
            return buf.getvalue(), None
        except ModuleNotFoundError:
            try:
                buf = BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as xw:
                    dfx.to_excel(xw, index=False, sheet_name="data")
                return buf.getvalue(), None
            except Exception as e2:
                return None, e2
        except Exception as e:
            return None, e

    xlsx_blob, xerr = _xlsx_bytes(df)
    with col3:
        if xlsx_blob is not None:
            st.download_button("⬇️ XLSX", data=xlsx_blob, file_name=f"{base}.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               use_container_width=True)
        else:
            st.caption(f"XLSX unavailable: {xerr}. Install `XlsxWriter` or `openpyxl`.")



def render_overview():
    """Entry point called from pages/1_Overview.py."""
    state = _init_state()
    filters = _sidebar(state)

    st.title("Overview")
    log_event("ui_open", page="overview", version=VERSION, mode=st.session_state.get("mode", "Test"))
    _header()

    base_df = state.get("df")
    df = _apply_filters(base_df, filters) if base_df is not None else None

    if df is None:
        st.info("No dataset loaded yet. Use the uploader in the sidebar or proceed with Test data if bundled.")
    else:
        _metrics(df)
        _data_quality_block(df)

    if df is not None:
        st.subheader("Data Preview (first 500 rows, filtered)")
        st.dataframe(df.head(500), use_container_width=True)
        _export_block(df, filename_prefix="AAA_filtered")

    st.divider()

# === Route to Overview on first open ===
# При первом заходе принудительно отправляем пользователя на Overview,
# чтобы не было «белого экрана» при открытии корневой страницы ui_main.py.
if "boot_routed" not in st.session_state:
    st.session_state.boot_routed = True
    try:
        # путь указывается относительно каталога приложения, где лежит ui_main.py
        # у нас страницы в app/pages/, значит:
        st.switch_page("pages/1_Overview.py")
    except Exception:
        # На старых версиях Streamlit без switch_page просто покажем подсказку
        st.markdown(
            """
            ### Welcome to AAA
            Перейдите на **Overview** в левом меню, чтобы начать работу.
            """
        )
