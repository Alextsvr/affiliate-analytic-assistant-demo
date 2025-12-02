# app/pages/50_Tests_and_Health.py
from __future__ import annotations
import os
from pathlib import Path
from textwrap import shorten

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Tests & Health • AAA", page_icon="🧪", layout="wide")
st.title("🧪 Tests & Health")

# ---- gating: only in Test mode ----
mode = st.session_state.get("mode", "Test")
if mode != "Test":
    st.info("Эта страница доступна только в режиме **Test**. Переключи режим в сайдбаре.")
    st.stop()

# ---- imports from ui_main (safe fallbacks) ----
try:
    from app.ui_main import VERSION, get_run_id, utc_ts
except Exception:
    VERSION = "AAA Alpha ?"
    def get_run_id(): return "dev-run"
    def utc_ts(): return "0000-00-00T00:00:00Z"

# ---- header ----
colA, colB, colC = st.columns(3)
with colA:
    st.metric("Version", VERSION)
with colB:
    st.metric("Mode", mode)
with colC:
    st.metric("Run ID", get_run_id())

st.caption(f"UTC: {utc_ts()}")

st.divider()

# ---- environment checks ----
st.subheader("Environment")
env_ok = True
rows = []

# Python
import sys
rows.append(("Python", sys.version.split()[0], ">=3.9 recommended"))

# Pandas
try:
    import pandas as _pd
    rows.append(("pandas", _pd.__version__, "ok"))
except Exception as e:
    env_ok = False
    rows.append(("pandas", "missing", f"ERR: {e!r}"))

# PyArrow / XlsxWriter (optional)
for name in ("pyarrow", "xlsxwriter", "altair", "numpy"):
    try:
        mod = __import__(name)
        rows.append((name, getattr(mod, "__version__", "installed"), "ok"))
    except Exception:
        rows.append((name, "not installed", "optional"))

df_env = pd.DataFrame(rows, columns=["Package", "Version", "Notes"])
st.dataframe(df_env, use_container_width=True)

if not env_ok:
    st.warning("Некоторые обязательные пакеты отсутствуют. Установи зависимости (`pip install -r requirements.txt`).")

st.divider()

# ---- logs status ----
st.subheader("Logs")
root = Path(__file__).resolve().parents[2]
log_dir = root / "logs"
log_dir.mkdir(parents=True, exist_ok=True)

log_files = sorted(log_dir.glob("aaa_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
if not log_files:
    st.info("Файлы логов не найдены. Открой Overview, загрузите файл или сделайте экспорт — события запишутся в логи.")
else:
    latest = log_files[0]
    st.write(f"Последний лог: `{latest.name}` ({latest.stat().st_size} bytes)")

    # tail last N lines
    N = st.slider("Показать последние N строк", 20, 200, 60, 10)
    try:
        with latest.open("r", encoding="utf-8") as f:
            lines = f.readlines()[-N:]
        st.code("".join(lines), language="json")
    except Exception as e:
        st.warning(f"Не удалось прочитать лог: {e}")

st.divider()

# ---- quick data checks (optional upload here) ----
st.subheader("Quick Data Checks (optional)")
u = st.file_uploader("CSV для проверки (опционально)", type=["csv"])
if u is not None:
    try:
        df = pd.read_csv(u)
        st.success(f"Загружено {len(df):,} строк, {len(df.columns)} колонок → {u.name}")
        # minimal schema expectations
        required = [
            "date","source","campaign","adset","creative_id","geo",
            "impressions","clicks","spend","conversions","revenue",
        ]
        found = [c for c in required if c in df.columns]
        missing = [c for c in required if c not in df.columns]

        c1, c2 = st.columns(2)
        with c1:
            st.write("Найдено обязательных колонок:", len(found), "/", len(required))
            st.write(", ".join(found) if found else "—")
        with c2:
            if missing:
                st.warning("Отсутствуют:", icon="⚠️")
                st.write(", ".join(missing))
            else:
                st.success("Все обязательные колонки на месте!")

        # quick numeric sanity
        numeric_cols = ["impressions","clicks","spend","conversions","revenue"]
        probs = []
        for col in numeric_cols:
            if col in df.columns:
                bad = pd.to_numeric(df[col], errors="coerce").isna().sum()
                if bad > 0:
                    probs.append(f"{col}: {bad} non-numeric")
        if probs:
            st.warning("Обнаружены нечисловые значения: " + "; ".join(probs))
        else:
            st.caption("Числовые поля выглядят корректно.")
    except Exception as e:
        st.error(f"Не удалось прочитать CSV: {e}")

st.divider()

# ---- health summary ----
st.subheader("Health Summary")
bullets = []
bullets.append(f"• Version: **{VERSION}**, Mode: **{mode}**, Run: `{get_run_id()}`")
bullets.append(f"• Logs dir: `{log_dir.as_posix()}` — {'OK' if log_files else 'no files yet'}")
bullets.append("• Env: pandas + base deps — OK" if env_ok else "• Env: требуется установка зависимостей")
st.markdown("\n".join(bullets))

st.success("Страница доступна и работает в Test Mode. Можно переходить к следующему шагу.")
