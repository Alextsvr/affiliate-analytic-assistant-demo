#!/usr/bin/env bash
# launchers/run_linux.sh
# Linux runner with interactive menu (warm / cold)

set -euo pipefail
export PYTHONIOENCODING="utf-8"
export PYTHONUNBUFFERED="1"
export AAA_RUN_MODE="${AAA_RUN_MODE:-alpha}"

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT}"

VENV="${ROOT}/.venv"
PY="${VENV}/bin/python"
STREAMLIT="${VENV}/bin/streamlit"

LOGS="${ROOT}/logs"
mkdir -p "${LOGS}"

# ── entrypoint candidates ───────────────────────────────
ENTRYPOINT=""
for CAND in \
  "${ROOT}/app/pages/1_Overview.py" \
  "${ROOT}/app/main.py" \
  "${ROOT}/streamlit_app.py" \
  "${ROOT}/dashboard.py"
do
  [[ -f "$CAND" ]] && { ENTRYPOINT="$CAND"; break; }
done

[[ -z "${ENTRYPOINT}" ]] && { echo "[ERROR] Entrypoint not found"; exit 1; }

[[ ! -x "${PY}" ]] && { echo "[ERROR] .venv not ready, run install_requirements.sh first"; exit 1; }
[[ ! -x "${STREAMLIT}" ]] && { "${PY}" -m pip install -U streamlit; }

# ── меню ───────────────────────────────────────────────
echo "======================================"
echo "   Select run mode:"
echo "   [W] Warm start"
echo "   [C] Cold start"
echo "   [Q] Quit"
echo "======================================"
read -n1 -p "Your choice: " CHOICE
echo

case "$CHOICE" in
  [Ww]) MODE="warm" ;;
  [Cc]) MODE="cold" ;;
  [Qq]) echo "Exiting."; exit 0 ;;
  *)    echo "Unknown choice, defaulting to warm"; MODE="warm" ;;
esac

# ── logging ────────────────────────────────────────────
RUN_TS="$(date +'%Y%m%d_%H%M%S')"
RUN_LOG="${LOGS}/run_${RUN_TS}.log"
WARM_MARK="${LOGS}/run_warm.txt"
COLD_MARK="${LOGS}/run_cold.txt"

if [[ "${MODE}" == "warm" ]]; then
  ln -sf "$(basename "${RUN_LOG}")" "${WARM_MARK}"
else
  ln -sf "$(basename "${RUN_LOG}")" "${COLD_MARK}"
fi

echo "[INFO] ROOT:       ${ROOT}"
echo "[INFO] ENTRYPOINT: ${ENTRYPOINT}"
echo "[INFO] MODE:       ${MODE}"
echo "[INFO] LOG FILE:   ${RUN_LOG}"
echo

# ── cold-start hook ────────────────────────────────────
if [[ "${MODE}" == "cold" ]]; then
  echo "[INFO] Running cold-start hook..."
  # сюда можно воткнуть миграции / прогрев / очистку кэша
fi

# ── run streamlit ──────────────────────────────────────
export AAA_RUN_MODE PYTHONUNBUFFERED

set +e
"${STREAMLIT}" run "${ENTRYPOINT}" 2>&1 | tee -a "${RUN_LOG}"
EXIT_CODE="${PIPESTATUS[0]}"
set -e

echo
echo "[INFO] Logs: ${RUN_LOG}"
echo "[INFO] Markers: ${WARM_MARK} / ${COLD_MARK}"
exit "${EXIT_CODE}"
