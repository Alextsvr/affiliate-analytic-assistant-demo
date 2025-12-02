@echo off
setlocal
REM Activate venv if you want (optional)
REM call ".venv\Scripts\activate.bat"

REM Build package
python build\package.py
if errorlevel 1 (
  echo Build failed
  exit /b 1
)
echo Done.
