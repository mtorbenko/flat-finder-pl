@echo off
rem Windows: double-click to start. Prepares everything on the first run.
chcp 65001 >nul
cd /d "%~dp0"
set "PLAYWRIGHT_BROWSERS_PATH=%CD%\.browsers"
set "PYTHONUTF8=1"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>nul
if errorlevel 1 (
  echo Потрібен Python 3.11 або новіший: https://www.python.org/downloads/
  echo Під час встановлення познач "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Перший запуск: готую середовище...
  %PY% -m venv .venv || goto :failed
)
.venv\Scripts\python -c "import flat_finder, playwright, certifi, fastapi, uvicorn" 2>nul
if errorlevel 1 (
  .venv\Scripts\python -m pip install --quiet -e . || goto :failed
)
.venv\Scripts\python -c "from pathlib import Path; from playwright.sync_api import sync_playwright; p=sync_playwright().start(); ok=Path(p.chromium.executable_path).exists(); p.stop(); raise SystemExit(0 if ok else 1)" 2>nul
if errorlevel 1 (
  echo Завантажую Chromium для пошуку ^(лише під час першої підготовки^)...
  .venv\Scripts\python -m playwright install chromium || goto :failed
)
.venv\Scripts\flat-finder
pause
exit /b 0

:failed
echo Не вдалося підготувати програму. Перевір інтернет і спробуй ще раз.
pause
exit /b 1
