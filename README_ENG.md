# Affiliate Analytics Assistant (AAA) — Alpha Build (MVP)

Streamlit-based MVP for affiliate/marketing analytics: offline demo on test data, modular ETL (ingest → enrich → analyze → visualize → export), actionable insights and lightweight recommendations.

---

## What you get

- **Unified schema + adaptive aliases**  
  CSV/Parquet with arbitrary column names are auto-mapped into the v1 unified schema (`date, source, campaign, adset, creative_id, geo, device, impressions, clicks, spend, conversions, revenue`). Numeric fields are coerced (thousand separators, spaces, commas vs dots) and safe-cast to numbers.
- **Dashboards (Streamlit)**  
  `Overview`, `Forecast`, `Insights (Top movers + mini-recs)`, `Data quality`, `Anomalies (EWMA/Z-score)`, `Budget Advisor`.
- **Offline demo**  
  Runs fully offline using the included test pack; no external APIs required.
- **Exports**  
  CSV / JSONL everywhere it makes sense; Forecast also supports XLSX (via openpyxl/xlsxwriter).
- **Logs & snapshots**  
  Build/runtime logs under `logs/`; snapshot script to stamp builds and aid reproducibility.
- **“3 clicks to insight” UX**  
  Pick period → filter (GEO/source/campaign/creative) → get insights + recommended actions.

---

## Repo layout (top level)

```
app/                # Streamlit UI (ui_main + pages/*)
core/               # core utils/analytics helpers (used by pages)
data/               # sample & processed data (cache, test CSVs/Parquet)
exports/            # exported files go here
launchers/          # launch scripts (Windows / Linux)
logs/               # run logs (created at runtime)
qa/                 # smoke tests, quick checks
scripts/            # snapshot & packaging helpers
build/, tools/, etc # packaging / maintenance
```

---

## Requirements

- Python **3.10+** (3.11 OK).  
- Core app deps are pinned in `requirements.txt` (Streamlit, pandas, pyarrow, openpyxl/xlsxwriter, Altair, etc.).
- Dev/CI helpers live in `requirements-dev.txt` (pytest/black/flake8).
- QA/demo extras are in `requirements-qa.txt` (requests, plotly, Streamlit, PyYAML pins for smoke tests).

> Tip: if you just want to run the app, `requirements.txt` is sufficient. Devs/CI can add `-r requirements-dev.txt`, and QA rigs can add `-r requirements-qa.txt`.

---

## Quick start

### Windows (recommended path)

1. **Install deps once**  
   Double-click: `launchers\install_deps.bat`  
   This will:
   - ensure a venv exists (`.venv\`),
   - upgrade `pip`,
   - install from `requirements.txt` (and, if present, `requirements-qa.txt` / `requirements-dev.txt`).

2. **Run the app**  
   Double-click: `launchers\run_windows.bat`  
   Choose:
   - **[1] Cold run** — clears data cache → snapshots build → starts Streamlit  
   - **[2] Warm run** — snapshots build → starts Streamlit

   The launcher writes logs into `logs\` and shows where they are at the end.

> If Windows blocks script execution, right-click the `.bat` → *Run anyway*, or adjust Defender/SmartScreen as appropriate.

### Linux

```bash
cd launchers
chmod +x run_linux.sh install_deps_linux.sh
./install_deps_linux.sh     # one time
./run_linux.sh              # menu with [1] Cold / [2] Warm
```

The Linux launcher mirrors Windows behavior (create/activate venv locally, install deps, run Streamlit headless).

---

## Using your own data

- Upload CSV/Parquet on any page that has the uploader (or via **Overview** first).  
- Aliases will auto-map common variations, e.g. `amount_spent → spend`, `payout/turnover → revenue`, `campaign_name → campaign`, `country_code → geo`, and so on.  
- Numeric cleaning handles thin spaces, non-breaking spaces, thousand separators, and decimal comma → dot.

If a critical field like **date** is missing/ambiguous, the UI will show a gentle message with what’s expected.

---

## Exports

- **CSV** everywhere (tables, budget diffs, summaries).  
- **Forecast**: CSV, JSONL (UTC ISO date strings), and **XLSX** (requires `openpyxl`/`XlsxWriter`; installed by default per requirements).

---

## QA / Health

- **Smoke test**:  
  ```bash
  python scripts/qa/smoke_test.py
  ```
  Prints a short JSON summary about schema/key fields.

- **Tests & Health page** in the app gives quick runtime checks on data quality and page availability.

---

## Packaging

- **Build zip**:  
  ```bash
  python build/package.py
  ```
  Produces a portable archive under `dist/` with the app, data, and launchers.

---

## Troubleshooting

**White screen at app start**  
- This is typically a Streamlit render stall when no page content is yet injected.  
- We explicitly throw a “Loading UI…” placeholder and force `st.rerun()` if necessary; if you still see a blank pane, refresh the browser tab or use the top-left nav to open **Overview**.  
- Ensure you’re on the pinned Streamlit version from `requirements.txt`.

**“No module named streamlit/plotly” after installation**  
- Run the dependency installer again from the **same** folder where `.venv` lives:  
  - Windows: `launchers\install_deps.bat`  
  - Linux: `./launchers/install_deps_linux.sh`  
- If you manage the venv yourself, activate it and run:
  ```bash
  python -m pip install -r requirements.txt
  ```
  (Optionally add `-r requirements-qa.txt` / `-r requirements-dev.txt`.)

**Port already in use (8501)**  
- Close previous Streamlit sessions or run:
  ```bash
  streamlit run app/ui_main.py --server.port 8502
  ```

**Windows: venv creation errors**  
- Install Python 3.10+ from python.org (add to PATH) and re-run the installer.  
- If corporate proxies interfere, set `PIP_INDEX_URL` / `PIP_TRUSTED_HOST` env vars before installing.

---

## Mode & logging

- `AAA_RUN_MODE=alpha` (default) — shown in the UI header for clarity.  
- Logs live in `logs/` (`run_launch.txt`, `run_warm.txt`, `run_cold.txt`), and the Streamlit console also prints errors (check terminal).

---

## Roadmap (post-Alpha)

- Module contract stabilization, multi-touch attribution v2, richer NLP on creatives, fraud heuristics.
- Export actions (push to ad platforms) in a controlled “Prod” mode.
- More data connectors (Meta/GA4) with offline fallbacks.

---

## License

Internal prototype (Alpha). All rights reserved to the project owners.
