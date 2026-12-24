#!/bin/bash
# Installs only this folder in an empty place, like Databricks does, and plays one trade.
set -euo pipefail
command -v uv >/dev/null || uv() { uvx uv@0.13.15 "$@"; }
here=$(cd "$(dirname "$0")/.." && pwd)
place=$(mktemp -d)
trap 'rm -rf "$place"' EXIT
cp -R "$here/src" "$here/packages" "$here/pyproject.toml" "$here/uv.lock" "$here/README.md" "$here/app.yaml" "$place"
cd "$place"
uv sync --quiet --locked --no-dev
.venv/bin/python - <<'PYTHON'
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_round

import stock_app.web

game = GameRound(("A",), ((1_000,), (1_250,)), 10_000)
assert play_round(game, [[Order("A", "buy", 4)]])[-1].total == 11_000
print("The app works without the folders next to it.")
PYTHON
