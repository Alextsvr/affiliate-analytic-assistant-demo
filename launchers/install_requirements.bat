@echo off
setlocal EnableExtensions
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

rem ── ROOT / VENV / PY ─────────────────────────────────────
pushd "%~dp0\.." >nul
set "ROOT=%CD%"
popd >nul
cd /d "%ROOT%"

set "VENV=%ROOT%\.venv"
set "PY=%VENV%\Scripts\python.exe"

rem ── create venv if missing ───────────────────────────────
if not exist "%PY%" (
  echo [INFO] .venv not found. Creating...
  set "SYS="
  for %%C in ("py -3.11" "py -3.10" "py -3" "python" "python3") do (
    call %%~C -V >nul 2>&1 && set "SYS=%%~C" && goto :_have_py
  )
  echo [ERROR] System Python 3.10+ not found. Install Python and re-run.
  pause & exit /b 1
:_have_py
  %SYS% -m venv ".venv" || (echo [ERROR] Failed to create venv & pause & exit /b 1)
)

rem ── upgrade pip ───────────────────────────────────────────
"%PY%" -m pip install -U pip setuptools wheel

rem ── install requirements (если файлы есть) ───────────────
if exist "%ROOT%\requirements.txt"     "%PY%" -m pip install -r "%ROOT%\requirements.txt"
if exist "%ROOT%\requirements-qa.txt"  "%PY%" -m pip install -r "%ROOT%\requirements-qa.txt"
if exist "%ROOT%\requirements-dev.txt" "%PY%" -m pip install -r "%ROOT%\requirements-dev.txt"

rem ── core safety net (всегда дотягиваем базу) ─────────────
"%PY%" -m pip install -U ^
  streamlit plotly pandas pyarrow XlsxWriter scikit-learn scipy python-dotenv

echo.
echo [OK] Dependencies are ready.
pause
endlocal
