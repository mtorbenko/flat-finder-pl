#!/bin/zsh
# macOS: double-click to look for a New Year's house. The table opens in the browser and fills in as it goes.
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then
  printf 'Спершу один раз запусти Start.command: він готує середовище.\n'
  read -r '?Натисни Enter, щоб закрити'
  exit 1
fi
.venv/bin/python sylwester/sylwester.py
read -r '?Готово. Натисни Enter, щоб закрити'
