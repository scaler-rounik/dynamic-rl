# World Driver (`wd`)

Makes any RL clone app dynamic from the outside. While a person or an AI agent uses a clone, simulated other
people and the passage of time keep changing what the clone stores: slots get booked, reviews arrive, an office
cancels an appointment, messages come in and people reply. Pages opened through the driver's proxy show those
changes live, without a manual refresh.

One generic codebase drives every clone. There is no per-clone code and no change to any clone repo. A clone only
gets generated data: `clones/<clone>/world.yaml` and friends, plus a category pack.

**The one rule:** the driver changes only what a clone stores in its database and reads back. When a value is
computed in code (a price formula, a status derived from the time), the readiness check reports it and does not
work around it.

## Install

```bash
cd ~/codingplayground/scaler-worlds
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"       # driver + pytest
uv pip install --python .venv/bin/python -e ".[ui]"        # optional: Playwright, only for `wd check --ui` and demos
```

The LLM is optional. To use one, set the provider and model in `llm.yaml`, and put the key in a gitignored `.env`
(e.g. `OPENAI_API_KEY=...`). The driver reads the key from the environment only; it never prints, logs or copies it.
With no key everything still works: text comes from the seed data or templates, and `talk` is off.

## Run a clone locally (never from its repo)

A clone's own `./run.sh --dev` writes into its repo: it rebuilds `backend/data/data.db` and creates `.venv` and
`node_modules`. So the driver runs clones only from disposable copies:

```bash
scripts/sandbox.sh rl_zocdoc 8101 3101              # api :8101, web :3101 (the web port also serves /api)
API_ONLY=1 scripts/sandbox.sh rl_bill 8103 3103     # backend only: enough for init/check without --ui
```

The copy goes into `.sandboxes/<clone>` (`git clone --local --no-hardlinks`). A clone whose DB is not in git is
seeded inside the copy with its own `migrate.sh` and `seed.py`. Each copy has its own clock-start file.

## Adding a clone

Add an entry to `clones.yaml`. Nothing else:

```yaml
rl_zocdoc:
  url: http://localhost:3101          # where the clone runs locally
  repo_path: ../dynamic-rl/rl_zocdoc  # read-only
  pack: health                        # optional, guessed if missing
  auth: none                          # or {user: ENV_VAR, password: ENV_VAR} / {key: ENV_VAR}
  agent_user_id: null                 # optional; normally from the clone's config.yaml
```

Then run `wd init rl_zocdoc` and `wd check rl_zocdoc`. Run both while nobody is using the clone: they call
write endpoints and fire events, and undo everything after their start marker (a browser tab left open on the clone
counts as someone using it).

## Commands

| command | what it does |
|---|---|
| `wd init <clone>` | Discovers the six building blocks and maps them to processes; writes `world.yaml` (the `generated:` section only; `overrides:` is kept). Also learns write templates (each write endpoint is called once as the agent and undone), and builds the protected set from grader tasks (read-only git). `--no-learn`, `--no-protect` skip those two steps. |
| `wd check <clone> [--ui]` | Readiness check. Each process fires one real event, is read back through the clone's own GET endpoints, is checked for invariants, and is undone. `--ui` also checks it on screen through the proxy (no manual reload). Writes `readiness.md`/`.json`; failing processes are disabled. |
| `wd run <clone> --mode live\|episode [--seed N] [--duration 10m] [--speed N] [--port 9080] [--start ISO] [--instant] [--busy N] [--reply-in MIN-MAX]` | Live: always on. Episode: seeded, scheduled up front, recorded. `--port` also serves the proxy. `--instant` fires an episode's schedule back to back. `--busy` multiplies every rate (demos). `--reply-in 3-8` makes people answer within 3–8 s instead of the pack's realistic minutes (seeded, so episodes still replay). |
| `wd replay <run-id>` | Reverts to the run's exact start (agent and human changes since then included) and re-applies its recorded operations; compares every change. |
| `wd fire <clone> <process> [--where SQL]` | One event now, optionally aimed at specific rows. |
| `wd reset <run-id> [--all]` | Undoes the run's world changes; people's own changes stay. `--all`: back to the run's exact start, undoing agent and human changes too (an episode reset). |
| `wd reset <clone>` | Undoes every change the driver made (`world:*` rows); agent and human changes stay. |
| `wd proxy <clone> [--port 9080]` | Live-update proxy. Open the clone through it to see changes without refreshing. |
| `wd status` | Registered clones, whether they are up, their world files. |
| `wd llm test` | Checks the configured LLM answers with valid JSON (never shows the key). |
| `wd baseline take\|verify` | Read-only snapshots of every repo under `../dynamic-rl`, to prove nothing there changed. |

## Files

```
clones.yaml                 registry (the only thing a person adds for a new clone)
llm.yaml                    optional LLM provider/model and the *name* of the key's env var
packs/<category>.yaml       realistic numbers only: 24-hour activity, rates, delays, noise, text templates
schema/world.schema.json    validates world.yaml
clones/<clone>/
  world.yaml                generated (rewritten by wd init) + overrides (yours, always kept)
  templates.json            learned write templates (replayable as SQL) + endpoints that could not be learned, and why
  protected.json            rows existing grader tasks depend on
  fingerprint.json          sha256 of openapi.json and of the table/column list at init (drift detection)
  readiness.md / .json      the readiness check
  demo.yaml                 optional: what scripts/ui_demo.py shows a person
runs/<run-id>/              meta.json, schedule.jsonl, events.jsonl, llm.jsonl, checksums.json, replay.json
.sandboxes/ .baselines/ .env runs/    local only (gitignored)
```

### world.yaml

```yaml
extends: packs/health.yaml
generated:          # rewritten by `wd init`
  agent: {table: patient_users, key: id, id: 1}
  clock: {mode: frozen, anchor: '2026-07-23T00:00:00Z'}
  refresh: focus    # or reload (when the frontend turns focus re-fetch off)
  processes:
  - name: take:appointment_slots.is_booked
    kind: take
    table: appointment_slots
    target: {where: '"is_booked" = 0', upcoming: slot_date, order: [slot_date, slot_time, id]}
    params: {set: {is_booked: 1}}
    actor: {synthetic: patient}
    confidence: 0.85
    enabled: true
overrides:          # yours; kept on every `wd init`
  processes:
    take:appointment_slots.is_booked: {rate: 20}
    drift:providers.rating: {enabled: true}
  dynamic_tasks: []  # task ids whose protected rows may change
```

## How it works

- **Building blocks:** entity, resource, lifecycle, quantity, time window and actor. They are found from names
  plus data (distinct values, foreign keys, who owns which rows) and the values the backend writes.
- **Processes:** eight generic ones, written once:
  - `arrival`: new rows from other people;
  - `take`: someone else uses up a resource;
  - `advance`: a status moves on;
  - `drift`: a number changes;
  - `expire`: time passes a stored end;
  - `cancel`: something offered is withdrawn;
  - `cascade`: a change spreads, e.g. a notification;
  - `talk`: an LLM-backed reply.
- **Undo:** every clone has change-log triggers that store full old and new rows plus the rowid. The driver
  reverts from that log: delete inserts, restore updates, re-insert deletes. With `purge`, it also removes the log
  rows, so the clone ends exactly where it started.
- **Labels:** the change-log rows a driver write produced, and only those, get `author = world:<actor>`.
- **Determinism:** each process is a seeded Poisson stream thinned by the pack's activity curve. Every event
  fires at its scheduled virtual time with per-(seed, name) random streams. The same seed gives the same changes,
  and `wd replay` reproduces a run.
- **Live updates:** the proxy injects one script tag into HTML. The script polls `/__wd/version` (the latest
  change-log id). On a change it fires `online`, `focus` and `visibilitychange`, so SWR and React Query re-fetch.
  Clones that turn focus re-fetch off get a reload instead, but only when the person is idle, nothing typed is
  unsent and no dialog is open; scroll position is restored.

## Tests

```bash
.venv/bin/pytest            # 22 tests; tests/test_live_zocdoc.py also runs when the Zocdoc sandbox is up
```

They cover: classifiers, schedule determinism, episode determinism and replay, template parameterisation, undo,
proxy injection and pass-through, overrides kept on regeneration, no-key mode, LLM parsing/caching, and talk.
