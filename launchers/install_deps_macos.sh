#!/usr/bin/env bash
# Prepare venv and install dependencies on macOS (and Linux)
# - Creates .venv if missing
# - Installs requirements.txt, requirements-qa.txt, requirements-dev.txt (if present)
# - Ensures core runtime packages are installed (post-check)

set -Eeuo pipefail

# ── project root / logs ─────────────────────────────────────
cd "$(dirname "$0")/.."   # go to repo root
ROOT="$(pwd)"
LOGS="$ROOT/logs"
mkdir -p "$LOGS"
LOG="$LOGS/install_deps_macos.log"

VENV_DIR="$ROOT/.venv"
PY="$VENV_DIR/bin/python"

log() { echo -e "$*" | tee -a "$LOG" ; }

log "[debug] ROOT=$ROOT"
log "[debug] VENV_DIR=$VENV_DIR"

# ── find system python3 (3.10+) ────────────────────────────
SYS_PY=""
if command -v python3 >/dev/null 2>&1; then
  SYS_PY="python3"
elif command -v python >/dev/null 2>&1; then
  SYS_PY="python"
else
  log "[ERROR] System Python not found. Install Python 3.10+ (e.g. 'brew install python@3.11')."
  exit 1
fi

# version check (soft: warn if <3.10)
if ! "$SYS_PY" -c 'import sys; exit(0 if sys.version_info[:2] >= (3,10) else 1)'; then
  log "[WARN] $("$SYS_PY" --version) < 3.10. Some features may not work. Prefer Python 3.10+."
fi

# ── create venv if missing ─────────────────────────────────
if [[ ! -x "$PY" ]]; then
  log "[INFO] .venv not found. Creating with: $SYS_PY -m venv .venv"
  "$SYS_PY" -m venv "$VENV_DIR" || { log "[ERROR] Failed to create .venv"; exit 1; }
fi

# sanity check
if [[ ! -x "$PY" ]]; then
  log "[ERROR] .venv looks broken (no bin/python). Delete '.venv' and re-run."
  exit 1
fi

# ── upgrade pip/setuptools/wheel ───────────────────────────
log "[INFO] Upgrading pip/setuptools/wheel..."
"$PY" -m pip install -U pip setuptools wheel >>"$LOG" 2>&1

# ── install requirements (base / qa / dev) ─────────────────
REQ_BASE="$ROOT/requirements.txt"
REQ_QA="$ROOT/requirements-qa.txt"
REQ_DEV="$ROOT/requirements-dev.txt"

install_req() {
  local f="$1"
  if [[ -f "$f" ]]; then
    log "[INFO] Installing $(basename "$f") ..."
    "$PY" -m pip install -r "$f" >>"$LOG" 2>&1
  else
    log "[WARN] $(basename "$f") not found. Skipping."
  fi
}

install_req "$REQ_BASE"
install_req "$REQ_QA"
install_req "$REQ_DEV"

# ── core safety net (post-check) ───────────────────────────
# Ensures runtime deps are present even if requirements* files missed them.
log "[INFO] Verifying core runtime packages..."
# mapping: pip-name -> import-name (for import check when it differs)
CORE_PIP_PKGS=(streamlit plotly pandas pyarrow XlsxWriter scikit-learn scipy python-dotenv)
CORE_IMPORTS=( streamlit plotly pandas pyarrow XlsxWriter sklearn      scipy dotenv )

for i in "${!CORE_PIP_PKGS[@]}"; do
  PIP_NAME="${CORE_PIP_PKGS[$i]}"
  MOD_NAME="${CORE_IMPORTS[$i]}"
  if ! "$PY" - <<PYCHK >>"$LOG" 2>&1
import importlib, sys
sys.exit(0 if importlib.util.find_spec("$MOD_NAME") else 1)
PYCHK
  then
    log "[INFO] Installing missing: $PIP_NAME"
    "$PY" -m pip install -U "$PIP_NAME" >>"$LOG" 2>&1 || {
      log "[WARN] Failed to install $PIP_NAME on first try, retrying..."
      "$PY" -m pip install -U "$PIP_NAME" >>"$LOG" 2>&1
    }
  else
    log "[OK] $PIP_NAME present"
  fi
done

# ── done ───────────────────────────────────────────────────
log ""
log "[OK] Dependencies are ready."
log "    Log: $LOG"
echo
echo "✅ Done. You can now run:  launchers/run_linux.sh"
echo "(На macOS скрипт однотипен с Linux: меню Cold/Warm, логи в logs/)"
