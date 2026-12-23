#!/bin/bash
# Runs every check for the price tools, on both Python versions that Databricks uses.
# It never contacts Yahoo.
set -euo pipefail
cd "$(dirname "$0")"
uv() { uvx uv@0.13.15 "$@"; }

uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
pids=()
for version in 3.11 3.12; do
    UV_PROJECT_ENVIRONMENT=".venv/py$version" uv run --locked --python "$version" pytest -q -p no:cacheprovider &
    pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
echo "All checks passed on Python 3.11 and 3.12."
