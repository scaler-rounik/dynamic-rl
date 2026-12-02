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
| `wd run <clone> --mode live\|episode [--seed N] [--duration 10m] [--speed N] [--port 9080] [--start ISO] [--instant] [--busy N] [--reply-in MIN-MAX]` | Live: always on. Episode: seeded, scheduled up front, recorded. `--port` also serves the proxy. `--instant` fires an episode's schedule back to back. `--busy` multiplies every rate (demos). `--reply-in 3-8` makes people answer within 3–8 s instead of the pack's realistic minutes (seeded, so episodes still replay). `--unprotected`: fully dynamic, see below. |
| `wd impact <run-id>` | Which grader tasks a run's world changes touched: target / related / context (writes the run's `impact.json`). |
| `wd dashboard [--port 8700]` | The local web dashboard (below). |
| `wd replay <run-id>` | Reverts to the run's exact start (agent and human changes since then included) and re-applies its recorded operations; compares every change. |
| `wd fire <clone> <process> [--where SQL]` | One event now, optionally aimed at specific rows. |
| `wd reset <run-id> [--all]` | Undoes the run's world changes; people's own changes stay. `--all`: back to the run's exact start, undoing agent and human changes too (an episode reset). |
| `wd reset <clone>` | Undoes every change the driver made (`world:*` rows); agent and human changes stay. |
| `wd proxy <clone> [--port 9080]` | Live-update proxy. Open the clone through it to see changes without refreshing. |
| `wd status` | Registered clones, whether they are up, their world files. |
| `wd llm test` | Checks the configured LLM answers with valid JSON (never shows the key). |
| `wd baseline take\|verify` | Read-only snapshots of every repo under `../dynamic-rl`, to prove nothing there changed. |
| `wd oracle list\|write\|validate <clone> [<task>\|--all]` | Reference solutions (phase 3): `write` has the LLM draft a reactive oracle (a program that does the task through the app's API) and validates it, repairing it from the evidence; `validate` reruns the gate (world off 1.0, world on a fair pass at each aim × seed, nop and world-only below 1). `oracle_model` in `llm.yaml` (or `WD_ORACLE_MODEL`) picks a stronger model for drafting only. Saved in `oracles/<clone>/<task>/`. |
| `wd harbor build\|export\|run <clone>` | Harbor (phase 3): `build` makes the app and world-sidecar images; `export` writes Harbor task folders to `exports/harbor/<clone>/` (only tasks with a validated oracle); `run -a oracle\|nop\|<agent>` runs them with Harbor (installed in `.venv-harbor`) on local Docker and prints each trial's labelled rewards. |
| `wd variant list\|make <clone> [<task>\|--all] --kind reactive\|noise` | Task variants (phase 4): `reactive` has the LLM pick one concrete event from the menu this app's world can produce near the task (a slot taken right after the agent looked, a message carrying what to use) and write the new instruction and grader; `noise` reuses the task with seeded tool failures and a busier world. Saved in `variants/<clone>/staging/<id>/`; then `wd oracle write` (reactive) or `wd oracle validate` (noise). The gate drops a reactive variant whose base solution, replayed blindly, still passes. |
| `wd review board\|audit-llm\|decide <clone> ...` | The review workflow: author → gate → independent solver → LLM audit (advice) → a person's decision (`decide <clone> <task> approve\|changes\|reject --by <name>`). Records in `reviews/<clone>/`. |
| `wd dataset create\|add\|build\|export\|check` | Versioned datasets: a canary GUID, public dev seeds and secret held-out seeds (only a commitment is committed), immutable versions in `datasets/<name>/versions/<v>/manifest.json`, Harbor export of the dev or held-out split to `exports/datasets/`. |
| `wd world-serve`, `wd world-collect <dir>` | Inside an exported task: the world sidecar, and its evidence for Harbor's separate verifier. |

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
runs/<run-id>/              meta.json, schedule.jsonl, events.jsonl, llm.jsonl, checksums.json, replay.json,
                            status.json (live, every second), impact.json (unprotected runs)
runs/tasks/<task-run-id>/   run.json, llm.jsonl, changes-*.jsonl, FEATURES.suggested.md
tasks/<repo>/branches/      mirror of each atomic-feature-tasks branch's grader/ folder (read-only git)
tasks/<repo>/generated/     tasks generated from a FEATURES.md (task.json, grader.py, auxiliary_data.json, check.json)
uploads/<repo>/             uploaded FEATURES.md files
state/                      the dashboard's processes, logs
.sandboxes/ .baselines/ .env runs/ tasks/ uploads/ state/    local only (gitignored)
```

## Fully dynamic runs, tasks and the dashboard

**Protection is a choice.** By default the world never changes rows that existing grader tasks name
(`protected.json`). `wd run --unprotected` turns that off: the world may change anything, and the run's
`impact.json` lists, for every task in `protected.json`, how close the world came:
`target` (changed a row the task names) > `related` (changed a row pointing at one, e.g. that doctor's slot) >
`context` (changed a table the task reads) > untouched.

**Task sandboxes.** Branch tasks were written for the data on their `atomic-feature-tasks` branch, which can differ
from `main`'s (Zocdoc's `main` renamed every provider; Slack's tasks use ids its seed no longer makes). A registry
entry `<repo>@tasks` with `sandbox_ref: <branch>` runs the repo's current code on that branch's `data.db` (read
with `git show`, never written). `protected.json` marks tasks whose target ids or page slugs are missing from a
sandbox's data (`partial`, `data-mismatch`).

**A task run** (dashboard, or `TaskRun` in `taskrun.py`):
1. grade the start state (a task that already passes cannot measure anything);
2. start the world, fully dynamic, optionally *aimed* at the task: the world's own processes restricted to the
   task's rows and rows pointing at them, fired early (`light` 3, `heavy` 60, `all` until nothing is left);
3. the task is done by the API agent (an LLM using the clone's own endpoints from OpenAPI, never SQL, state or
   grading endpoints) or by a person in the browser;
4. grade the end state, record every agent and world change and the impact on this task;
5. optional baseline: the same agent on the same start state with the world off;
6. a verdict (`passed`, `passed-despite-world`, `failed-because-of-world`, `failed-even-without-world`, ...) and an
   LLM explanation: why the grader failed, and how the feature's FEATURES.md section could change (a diff, and the
   suggested file);
7. undo everything, so the next task starts from the same state.

**FEATURES.md.** Upload one (or use the branch's); tasks are matched to features by `task_core_feature`. "Generate"
writes one task per feature in the clones' format; each is checked: the grader compiles, does not already pass,
and the rows and pages it names exist.

**Activity.** Each pack has a 24-hour activity curve in its own timezone, with a floor (`activity_floor`, default
0.2 of the busiest hour) so a world is quiet at night but never dead. People answer direct messages, mentions, and
messages to small groups (under 8 people: up to two of them), by replying, reacting or voting on a poll.

**Where the LLM is used.** Timing, targets and row shapes are always scripted and seeded. The LLM (only with a key)
decides how people answer the agent (reply, react, vote) and, with "LLM writes people's text" (`wd run --llm-text`,
on by default for live worlds, off for episodes; a dashboard checkbox), writes the prose people post: a chat message
sees the conversation so far and its author; another row sees its own details and what it is about (a review: the
rating, the doctor and specialty). Codes, colours and system notices (templates) are never sent to the LLM; without a
key, text is reused from the clone's own data.

**A clone whose page does not build.** The dashboard also loads each running clone's web page (the API can answer
while the page fails to build) and shows "page build error" with the message. `turbopack: true` in `clones.yaml`
starts that sandbox with `next dev --turbopack` (same code, another bundler) for a clone whose own webpack dev build
breaks; fix the clone itself with the patch in `patches/` when there is one.

**`wd dashboard`** (http://127.0.0.1:8700, local only) does all of this without a terminal: register a repo,
start its sandbox, init, check, start a (fully dynamic) world, open the live app; sync tasks from branches
(and see whether a branch exists); queue task runs for the agent or do them by hand; read each run's timeline,
grades, impact, explanation and FEATURES.md diff; upload FEATURES.md and generate tasks; and metrics: world events,
LLM calls/tokens/estimated cost by purpose, model and clone, live queues (world events coming up, replies people
will send), task runs queued, and tasks not queued with the reason. It only stops processes it started.
Everything it saves stays under this folder.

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
