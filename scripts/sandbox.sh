#!/usr/bin/env bash
# Run a template clone from a disposable copy, never from its repo.
#
#   scripts/sandbox.sh <clone> <api_port> <web_port> [seed_db]
#   API_ONLY=1 scripts/sandbox.sh ...   backend only (enough for wd init / wd check without --ui)
#   SANDBOX_REF=<git ref> scripts/sandbox.sh rl_x@tasks ...   the repo's code with that ref's data.db
#   SANDBOX_TURBOPACK=1 scripts/sandbox.sh ...   `next dev --turbopack` (clones.yaml `turbopack: true`), for a clone
#                                               whose own webpack dev build is broken; the code is not changed
#
# <clone> may be "<repo>@<variant>": the copy goes to .sandboxes/<repo>@<variant>, the source is ../dynamic-rl/<repo>.
# With SANDBOX_REF (e.g. an atomic-feature-tasks branch), the copy keeps the repo's current code and gets that ref's
# backend/data/data.db (read with `git show <ref>:<path>`), the data the branch's tasks were written for. Current
# code, because older branch code may freeze less of the clock (e.g. only utcnow, not date.today).
#
# 1. Clones ../dynamic-rl/<clone> into .sandboxes/<clone> (git clone --local --no-hardlinks), once.
# 2. Optional seed_db: copied (with its -wal file) to the sandbox's backend/data/data.db. With no seed_db and no
#    data.db in git, the clone's own `migrate.sh upgrade head` + `scripts/seed.py` build one inside the sandbox.
# 3. Does what the clone's own `./run.sh --dev` does (deps, sync_state_and_triggers.py if present,
#    the reference clock from config.yaml), then starts uvicorn on <api_port> and `next dev` on <web_port>,
#    with the Next rewrite pointed at that backend. The clock-start file lives in the sandbox, so two
#    clones never share /tmp/rl-env-clock-started-at.
# Logs: .sandboxes/<clone>/.backend.log and .frontend.log. Stop with Ctrl-C (or kill the process group).
set -euo pipefail

CLONE=${1:?clone name}; API=${2:?api port}; WEB=${3:?web port}; SEED_DB=${4:-}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
REPO=${CLONE%%@*}
SRC="$ROOT/../dynamic-rl/$REPO"
BOX="$ROOT/.sandboxes/$CLONE"

[ -d "$BOX/.git" ] || git clone -q --local --no-hardlinks "$SRC" "$BOX"
if [ -n "${SANDBOX_REF:-}" ]; then
  WANT=$(git --no-optional-locks -C "$SRC" rev-parse "$SANDBOX_REF^{commit}")
  if [ "$(cat "$BOX/.data-ref" 2>/dev/null)" != "$WANT" ]; then
    git -C "$BOX" checkout -q -f "$(git -C "$BOX" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||' || echo main)"
    git --no-optional-locks -C "$SRC" show "$WANT:backend/data/data.db" > "$BOX/backend/data/data.db.new" || {
      echo "$SANDBOX_REF has no backend/data/data.db in git; pass the data as seed_db instead"; exit 1; }
    mv "$BOX/backend/data/data.db.new" "$BOX/backend/data/data.db"
    rm -f "$BOX/backend/data/data.db-wal" "$BOX/backend/data/data.db-shm"
    echo "$WANT" > "$BOX/.data-ref"
    echo "sandbox $CLONE: current code with the data of $SANDBOX_REF ($WANT)"
  fi
fi
if [ -n "$SEED_DB" ] && [ ! -f "$BOX/.seeded" ]; then
  cp "$SEED_DB" "$BOX/backend/data/data.db"
  [ -f "$SEED_DB-wal" ] && cp "$SEED_DB-wal" "$BOX/backend/data/data.db-wal"
  touch "$BOX/.seeded"
fi

export RL_ENV_CLOCK_FILE="$BOX/.clock-started-at"
cd "$BOX/backend"
uv sync --no-dev -q
if [ ! -f data/data.db ]; then
  echo "seeding $CLONE inside the sandbox (migrate + seed.py)..."
  ./scripts/migrate.sh upgrade head >/dev/null 2>&1 || uv run -q alembic upgrade head
  uv run -q python scripts/seed.py >"$BOX/.seed.log" 2>&1
fi
if [ -f scripts/sync_state_and_triggers.py ]; then
  uv run -q python scripts/sync_state_and_triggers.py >/dev/null || true
elif [ -f scripts/generate_dbchangelog_triggers.py ] && \
     ! sqlite3 data/data.db "SELECT 1 FROM sqlite_master WHERE type='trigger' AND sql LIKE '%dbchangelog%' LIMIT 1" | grep -q 1; then
  # This clone's start scripts never install the change-log triggers (template request); its own generator does.
  echo "installing change-log triggers in the sandbox DB with the clone's own generate_dbchangelog_triggers.py"
  uv run -q python scripts/generate_dbchangelog_triggers.py >"$BOX/.triggers.log" 2>&1 || true
fi
if [ -z "${RL_ENV_CURRENT_DATE+x}" ]; then
  RL_ENV_CURRENT_DATE=$(uv run -q python -c 'from app.runtime_config import cfg_reference_timestamp; print(cfg_reference_timestamp())' 2>/dev/null | tail -n 1 || true)
  export RL_ENV_CURRENT_DATE
fi

pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup INT TERM EXIT

uv run -q uvicorn app.main:app --host 127.0.0.1 --port "$API" >"$BOX/.backend.log" 2>&1 &
pids+=($!)

if [ -z "${API_ONLY:-}" ]; then
  cd "$BOX/frontend"
  [ -d node_modules ] || pnpm install --frozen-lockfile --reporter=silent
  NEXT_ARGS=(-p "$WEB"); [ -n "${SANDBOX_TURBOPACK:-}" ] && NEXT_ARGS+=(--turbopack)
  NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:$API/api" pnpm exec next dev "${NEXT_ARGS[@]}" >"$BOX/.frontend.log" 2>&1 &
  pids+=($!)
fi

echo "sandbox $CLONE: api http://127.0.0.1:$API  web http://localhost:$WEB  (clock anchor: ${RL_ENV_CURRENT_DATE:-real time})"
wait
