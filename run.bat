@echo off
title WattWise
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  python -m venv .venv
)
echo Installing requirements...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo Install failed. See the error above.
  pause
  exit /b 1
)
echo Installing the OR-Tools campus scheduler (optional)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements-optimizer.txt
echo.
echo WattWise is starting at http://127.0.0.1:8765
echo Login: BMSIT-DEMO-ADMIN-01 / WattWise-Demo-2026
echo Close this window or press Ctrl+C to stop.
start "" cmd /c "timeout /t 6 >nul & start http://127.0.0.1:8765"
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
pause
