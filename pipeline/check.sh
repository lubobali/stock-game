#!/bin/bash
# Runs every check for the pipeline. It uses a small Spark on this computer, never Databricks.
set -euo pipefail
cd "$(dirname "$0")"
uv() { uvx uv@0.13.15 "$@"; }

uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
