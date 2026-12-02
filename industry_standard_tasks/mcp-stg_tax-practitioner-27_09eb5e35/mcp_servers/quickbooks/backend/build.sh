#!/usr/bin/env bash
set -euo pipefail

if [ ! -f "pyproject.toml" ]; then
  echo "pyproject.toml not found in $(pwd)" >&2
  exit 1
fi

uv sync --no-dev
