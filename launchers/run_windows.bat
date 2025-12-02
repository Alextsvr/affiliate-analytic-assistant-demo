@echo off
setlocal ENABLEEXTENSIONS
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

rem === 0) ROOT = родитель папки launchers ===
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

rem === 1) ENV ===
set "AAA_RUN_MODE=alpha"
set "PYTHONUNBUFFERED=1"

rem === 2) PATHS & LOGS ===
set "PYTHON_PATH=%ROOT%\.venv\Scripts\python.exe"
set "ENTRY_APP=%ROOT%\app\pages\1_Overview.py"
set "ENTRY_DASH=%ROOT%\dashboard\app.py"
set "LOGS=%ROOT%\logs"
if not exist "%LOGS%" mkdir "%LOGS%" >nul 2>&1
set "RUN_LOG=%LOGS%\run_launch.txt"

echo [debug] ROOT=%ROOT% > "%RUN_LOG%"
echo [debug] PYTHON_PATH=%PYTHON_PATH% >> "%RUN_LOG%"

if not exist "%PYTHON_PATH%" (
  echo [ERROR] venv Python not found: %PYTHON_PATH%
  echo Create venv first:  py -3.10 -m venv .venv
  pause
  exit /b 1
)

rem === 3) ENTRYPOINT (сначала app\main.py, иначе dashboard\app.py) ===
set "ENTRYPOINT="
if exist "%ENTRY_APP%" set "ENTRYPOINT=%ENTRY_APP%"
if "%ENTRYPOINT%"=="" if exist "%ENTRY_DASH%" set "ENTRYPOINT=%ENTRY_DASH%"

if "%ENTRYPOINT%"=="" (
  rem экранируем скобки внутри echo: ^( ^)
  echo [ERROR] No entrypoint found ^(app\pages\1_Overview.py or dashboard\app.py^) under %ROOT% >> "%RUN_LOG%"
  echo [ERROR] No entrypoint found ^(app\pages\1_Overview.py or dashboard\app.py^) under %ROOT%
  pause
  exit /b 2
)

echo [OK] Using Python: %PYTHON_PATH%
echo [OK] Entry:        %ENTRYPOINT%
echo [OK] Logs:         %LOGS%
echo [ok] Entry=%ENTRYPOINT% >> "%RUN_LOG%"

rem === 4) MENU ===
echo.
echo ===============================
echo   Affiliate Analytics Assistant
echo ===============================
echo [1] Cold run  (clear cache + snapshot + start)
echo [2] Warm run  (snapshot + start)
echo [Q] Quit
echo.
choice /c 12Q /n /m "Select: "
if errorlevel 3 goto :quit
if errorlevel 2 goto :warm
if errorlevel 1 goto :cold

:cold
  echo [COLD] Clearing "%ROOT%\data\cache"...
  if exist "%ROOT%\data\cache" rd /s /q "%ROOT%\data\cache"
  mkdir "%ROOT%\data\cache" >nul 2>&1

  echo [COLD] Snapshot...
  "%PYTHON_PATH%" "%ROOT%\scripts\make_snapshot.py"  >> "%RUN_LOG%" 2>&1

  echo [COLD] Starting Streamlit...
  chcp 65001 >nul
  set PYTHONIOENCODING=utf-8
  "%PYTHON_PATH%" -m streamlit run "%ROOT%\app\ui_main.py" >> "%LOGS%\run_cold.txt" 2>&1

  goto :end

:warm
  echo [WARM] Snapshot...
  "%PYTHON_PATH%" "%ROOT%\scripts\make_snapshot.py"  >> "%RUN_LOG%" 2>&1

  echo [WARM] Starting Streamlit...
  chcp 65001 >nul
  set PYTHONIOENCODING=utf-8
  "%PYTHON_PATH%" -m streamlit run "%ROOT%\app\ui_main.py" >> "%LOGS%\run_warm.txt" 2>&1

  goto :end

:quit
  echo Bye!
  goto :eof

:end
echo.
echo [INFO] Logs saved to:
echo   %RUN_LOG%
echo   %LOGS%\run_cold.txt / %LOGS%\run_warm.txt
echo (Закрой это окно после остановки Streamlit — логи уже на месте.)
pause
endlocal
