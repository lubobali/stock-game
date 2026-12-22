#!/bin/bash
# Runs every check that CI runs, on both Python versions that Databricks uses.
set -euo pipefail
cd "$(dirname "$0")"
uv() { uvx uv@0.13.15 "$@"; }

# A project's copy must be the approved engine.
if [ -f ../ENGINE_FINGERPRINT ]; then python3 tools/fingerprint.py ..; fi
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
# Where we edit the engine: say which projects still have an older copy.
for saved in ../*/ENGINE_FINGERPRINT; do
    [ -f "$saved" ] || continue
    python3 tools/copy_engine.py --check "$(dirname "$saved")" || echo "Copy the engine there before you commit."
done
