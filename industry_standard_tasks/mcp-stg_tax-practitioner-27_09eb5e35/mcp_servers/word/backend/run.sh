#!/usr/bin/env bash
set -euo pipefail

if [ ! -f "pyproject.toml" ]; then
  echo "pyproject.toml not found in $(pwd)" >&2
  exit 1
fi

uv sync --no-dev >/dev/null
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
