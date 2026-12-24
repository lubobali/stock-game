#!/bin/bash
# Runs every check for the AI players, on both Python versions. It never asks a real AI.
set -euo pipefail
cd "$(dirname "$0")"
uv() { uvx uv@0.13.15 "$@"; }

uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
for version in 3.11 3.12; do
  uv run --locked --isolated --python "$version" pytest -q
done
