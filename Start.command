#!/bin/zsh
# macOS: double-click to start. Prepares everything on the first run.
set -e
cd "$(dirname "$0")"
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.browsers"

if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  printf 'Потрібен Python 3.11 або новіший: https://www.python.org/downloads/\n'
  read -r '?Натисни Enter, щоб закрити'
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  printf 'Перший запуск: готую середовище…\n'
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import flat_finder, playwright, certifi, fastapi, uvicorn' 2>/dev/null; then
  .venv/bin/python -m pip install --quiet -e .
fi
if ! .venv/bin/python -c 'from pathlib import Path; from playwright.sync_api import sync_playwright; p=sync_playwright().start(); ok=Path(p.chromium.executable_path).exists(); p.stop(); raise SystemExit(0 if ok else 1)' 2>/dev/null; then
  printf 'Завантажую Chromium для пошуку (лише під час першої підготовки)…\n'
  .venv/bin/python -m playwright install chromium
fi
exec .venv/bin/flat-finder
