#!/usr/bin/env bash
# Affiliate Analytics Assistant — macOS launcher
# Analogue of run_windows.bat (Cold/Warm run, snapshot, logs)

set -Eeuo pipefail

# ---------- 0) ROOT (parent of launchers/) ----------
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ---------- 1) ENV ----------
export AAA_RUN_MODE="alpha"
export PYTHONUNBUFFERED=1
export PYTHONIOENCODING="utf-8"

# ---------- 2) PATHS & LOGS ----------
VENV_DIR="$ROOT/.venv"
PYTHON_PATH="$VENV_DIR/bin/python3"
ENTRY_APP="$ROOT/app/pages/1_Overview.py"
ENTRY_DASH="$ROOT/dashboard/app.py"
UI_MAIN="$ROOT/app/ui_main.py"

LOGS="$ROOT/logs"
mkdir -p "$LOGS"
RUN_LOG="$LOGS/run_launch.txt"

# small helper to log to file and console
log() { echo -e "$*" | tee -a "$RUN_LOG" ; }

# Debug header
: > "$RUN_LOG"
log "[debug] ROOT=$ROOT"
log "[debug] VENV_DIR=$VENV_DIR"
log "[debug] PYTHON_PATH=$PYTHON_PATH"

# ---------- 2a) venv presence (no auto-create here) ----------
if [[ ! -x "$PYTHON_PATH" ]]; then
  log "[ERROR] venv Python not found: $PYTHON_PATH"
  log "[HINT ] Run installer first:"
  log "       chmod +x launchers/install_deps_macos.sh"
  log "       ./launchers/install_deps_macos.sh"
  printf "\nPress Enter to exit..."; read -r _
  exit 1
fi

# ---------- 3) Entrypoint check (for info only) ----------
ENTRYPOINT=""
if [[ -f "$ENTRY_APP" ]]; then ENTRYPOINT="$ENTRY_APP"; fi
if [[ -z "$ENTRYPOINT" && -f "$ENTRY_DASH" ]]; then ENTRYPOINT="$ENTRY_DASH"; fi
if [[ -z "$ENTRYPOINT" ]]; then
  log "[ERROR] No entrypoint found (app/pages/1_Overview.py or dashboard/app.py) under $ROOT"
  printf "\nPress Enter to exit..."; read -r _
  exit 2
fi

log "[OK] Using Python: $PYTHON_PATH"
log "[OK] Entry (detected): $ENTRYPOINT"
log "[OK] UI Main:          $UI_MAIN"
log "[OK] Logs:             $LOGS"

# ---------- 4) MENU ----------
echo
echo "==============================="
echo "  Affiliate Analytics Assistant"
echo "==============================="
echo "[1] Cold run  (clear cache + snapshot + start)"
echo "[2] Warm run  (snapshot + start)"
echo "[Q] Quit"
echo

read -rp "Select [1/2/Q]: " CHOICE

case "${CHOICE:-}" in
  1|[cC])
    echo "[COLD] Clearing \"$ROOT/data/cache\"..."
    rm -rf "$ROOT/data/cache" 2>/dev/null || true
    mkdir -p "$ROOT/data/cache"

    echo "[COLD] Snapshot..."
    "$PYTHON_PATH" "$ROOT/scripts/make_snapshot.py" >>"$RUN_LOG" 2>&1 || true

    echo "[COLD] Starting Streamlit..."
    # Streamlit main UI
    "$PYTHON_PATH" -m streamlit run "$UI_MAIN" >>"$LOGS/run_cold.txt" 2>&1
    ;;

  2|[wW])
    echo "[WARM] Snapshot..."
    "$PYTHON_PATH" "$ROOT/scripts/make_snapshot.py" >>"$RUN_LOG" 2>&1 || true

    echo "[WARM] Starting Streamlit..."
    "$PYTHON_PATH" -m streamlit run "$UI_MAIN" >>"$LOGS/run_warm.txt" 2>&1
    ;;

  q|Q)
    echo "Bye!"
    exit 0
    ;;

  *)
    echo "Unknown choice. Bye!"
    exit 0
    ;;
esac

echo
echo "[INFO] Logs saved to:"
echo "  $RUN_LOG"
echo "  $LOGS/run_cold.txt / $LOGS/run_warm.txt"
echo "(Закрой это окно после остановки Streamlit — логи уже на месте.)"
