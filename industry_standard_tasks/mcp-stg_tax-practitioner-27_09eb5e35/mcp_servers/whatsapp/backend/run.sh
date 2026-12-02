#!/usr/bin/env bash
set -euo pipefail

if [ ! -f "pyproject.toml" ]; then
  echo "pyproject.toml not found in $(pwd)" >&2
  exit 1
fi

uv sync --no-dev >/dev/null

# Sync state_schema and dbchangelog triggers (drop existing, update schema, add triggers)
uv run python scripts/sync_state_and_triggers.py || true

uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
