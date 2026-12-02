@echo off
setlocal
cd /d "%~dp0"
title Gantry

if not exist ".venv\Scripts\python.exe" (
  echo [Gantry] .venv was not found in this folder.
  echo [Gantry] Create it once with:
  echo     python -m venv .venv
  echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
  echo.
  pause
  exit /b 1
)

echo [Gantry] Starting launcher...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-gantry.ps1" %*
set EXITCODE=%ERRORLEVEL%
echo.
if %EXITCODE% NEQ 0 (
  echo [Gantry] Launcher exited with an error.
) else (
  echo [Gantry] Launcher stopped.
)
pause
endlocal & exit /b %EXITCODE%
