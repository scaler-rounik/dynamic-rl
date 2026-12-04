# World Driver (`wd`): dynamic worlds for RL clone apps

RL clones are copies of real web apps (Zocdoc, Signal, Slack, Uber, ...) used to train and test AI agents. Out of
the box they are **frozen**: nothing changes unless the agent acts. Real apps are not like that. While an agent
books a doctor, another patient can take the slot; while it replies to a friend, a new message arrives.

The World Driver makes any clone **dynamic from the outside**. While a person or an AI agent uses a clone,
simulated other people and the passage of time keep changing what the clone stores: slots get booked, reviews
arrive, an office cancels an appointment, messages come in and people reply. Everything is seeded (the same seed
gives the same world), labelled and undoable, and pages opened through its live proxy update without a refresh.

On top of that it turns a clone's tasks into a **trustworthy dynamic benchmark**: repeated runs with controls and
statistics, fair grading in a moving world, validated answer keys (oracles), harder event-reactive and noisy task
variants, a review workflow, versioned datasets with a canary and held-out seeds, and export to
[Harbor](https://harborframework.com), the standard harness for agent benchmarks.

One generic codebase drives every clone. There is no per-clone code and **no change to any clone repo**: a clone
only gets generated data (`clones/<clone>/world.yaml` and friends) plus a category pack.

**Documentation**

| Doc | Read it for |
|---|---|
| [docs/GUIDE-ANY-APP.md](docs/GUIDE-ANY-APP.md) | **Start here to onboard a new app**: every step and button from the dashboard, what it does, what you should see, how to fix what goes wrong (worked example: Uber). |
| [docs/CONCEPTS.md](docs/CONCEPTS.md) | Every idea in plain words: world, seed, nop, oracle, gate, fair grade, Harbor, variants, canary, `reward.json` fields. |
| [docs/WORKFLOW.md](docs/WORKFLOW.md) | The whole pipeline, start to end, with one example: dashboard page, command and output of each step. |
| [docs/DOCKER.md](docs/DOCKER.md) | The Docker copy of a clone (containers you can watch) and how Harbor uses containers. |
| [docs/OUTPUTS.md](docs/OUTPUTS.md) | Where everything is saved: oracles, run folders, `reward.json`, datasets, exports. |
| [driver/world_driver/dashboard/API.md](driver/world_driver/dashboard/API.md) | The dashboard's JSON API. |
| [PROGRESS.md](PROGRESS.md) | Milestones and phases with their results, decisions and the incident log. |
| [REPORT.md](REPORT.md), [SURVEY.md](SURVEY.md) | The 10-clone generality report; the first survey of the clones. |
| [docs/research/INDUSTRY_STANDARD_TASKS.md](docs/research/INDUSTRY_STANDARD_TASKS.md) | The research and roadmap behind phases 1–5. |
| [docs/TASK.md](docs/TASK.md) | The original brief and hard rules. |

## Contents
- [One example](#one-example)
- [Status](#status)
- [Quick start](#quick-start)
- [The workflow](#the-workflow)
- [The dashboard](#the-dashboard)
- [Commands](#commands)
- [Adding a clone](#adding-a-clone)
- [Fully dynamic runs and tasks](#fully-dynamic-runs-and-tasks)
- [How it works](#how-it-works)
- [Code map](#code-map)
- [Safety rules](#safety-rules)
- [Tests](#tests)

## One example

Task on the Zocdoc clone: *"Book Dr. Yazd's first available slot."*

1. The agent lists Dr. Yazd's slots and sees 9:00, 10:00 and 11:00.
2. The World Driver lets another patient take 9:00 (labelled `world:patient-33` in the clone's change log).
3. The agent's booking of 9:00 fails; a good agent re-reads and books 10:00.
4. The grader checks the database. **Fair grading** undoes the world's changes first, so the agent is judged on its
   own work. The run writes `reward.json`, then everything is undone so the next run starts from the same state.

The task's **oracle** (a validated answer-key program) proves the task is solvable even while the world moves; the
**nop** control (nobody does anything) proves it can be failed. Exported to Harbor, the same task runs in fresh
containers with the world as a sidecar, so anyone can test their own agent on it.

## Status

| | What | State |
|---|---|---|
| M0–M8 | Survey, discovery, undo, engine, live proxy, readiness check, LLM layer and `talk`, generality pass over 10 clones | done |
| Phase 1 | Negative controls (nop, world-only), k-run evaluations with pass@1 ± SE, pass@k, pass^k, bands; `reward.json` | done |
| Phase 2 | Fair grading (neutral grade, void, collateral, met_world) and time policies (wall, paused, step) | done |
| Phase 3 | Reactive oracles with a validation gate; Harbor export with the world as a sidecar | done: Zocdoc 24/24, Signal 18/18 oracles; Harbor oracle 1.0 / nop 0.0 on every task |
| Phase 4 | Event-reactive and noise variants, review workflow, versioned datasets with canary and held-out seeds | done: `dynamic-zocdoc-signal@1.0.0`, 61 items (42 base, 7 reactive, 12 noise) |
| Docker copy | Run a clone as watchable containers beside the Mac copy; runs choose Mac or Docker | done: `rl_zocdoc@tasks` |
| Phase 5 | Scale (registry, remote sandboxes) and RL training | next |

Details and numbers: [PROGRESS.md](PROGRESS.md).

## Quick start

### Install
```bash
cd scaler-worlds
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"       # driver + pytest
uv pip install --python .venv/bin/python -e ".[ui]"        # optional: Playwright, for `wd check --ui` and demos
# optional, phase 3+: Harbor in its own venv (it pins other library versions)
uv venv .venv-harbor && VIRTUAL_ENV=.venv-harbor uv pip install harbor
```

Requirements: Python ≥ 3.11, `uv`, git; Docker Desktop for Harbor and Docker copies; Node + pnpm to run clone
websites. The clone repos are expected next to this one, in `../dynamic-rl/<repo>` (read only).

**The LLM is optional.** Set the provider and models in `llm.yaml` and put the key in a gitignored `.env`
(`OPENAI_API_KEY=...`). The driver reads the key from the environment only; it never prints, logs or copies it.
With no key everything still works: text comes from the seed data or templates, and `talk` and the API agent are off.

### Run a clone (never from its repo)
A clone's own `./run.sh --dev` writes into its repo, so the driver runs clones only from disposable copies:

```bash
scripts/sandbox.sh rl_zocdoc 8101 3101              # api :8101, web :3101 (the web port also serves /api)
API_ONLY=1 scripts/sandbox.sh rl_bill 8103 3103     # backend only: enough for init/check
SANDBOX_REF=refs/remotes/origin/atomic-feature-tasks/zocdoc-run1-20260727-acdc50 \
  scripts/sandbox.sh 'rl_zocdoc@tasks' 8111 3111    # the repo's code with the task branch's data
```

The copy goes into `.sandboxes/<clone>` (`git clone --local --no-hardlinks`). A clone whose DB is not in git is
seeded inside the copy with its own `migrate.sh` and `seed.py`. Each copy has its own clock-start file.

**A Docker copy beside it.** On a clone's dashboard page, **Docker → Start in Docker** builds the clone's own image
with its own `Dockerfile` (website + API) and starts three containers, `app`, `proxy` and (when started) `world`, on
their own address (`localhost:4111` beside the Mac copy's `3111`). Runs and evaluations then choose **Where it
runs: Mac copy | Docker copy**. See [docs/DOCKER.md](docs/DOCKER.md).

### Open the dashboard
```bash
.venv/bin/wd dashboard            # http://127.0.0.1:8700 (local only)
```
Then: **Clones** → a clone → Start, Init, Check, **Open live app** (the website through the live proxy), start a
live world and watch the page change; **Tasks** → pick a task → run it with the API agent, the oracle or by hand.

## The workflow

| # | Step | Dashboard | Command | Saved in |
|---|---|---|---|---|
| 1 | Sandbox copy (and optional Docker copy) | Clones → Start / Docker | `scripts/sandbox.sh` | `.sandboxes/<clone>/`, `exports/docker/<clone>/` |
| 2 | Learn the world | Clones → Init | `wd init <clone>` | `clones/<clone>/world.yaml`, `templates.json`, `protected.json` |
| 3 | Readiness check | Clones → Check | `wd check <clone> [--ui]` | `clones/<clone>/readiness.md` |
| 4 | Run a task | Tasks → Run | (dashboard) | `runs/tasks/<run>/run.json`, `reward.json` |
| 5 | Fair grade + controls | part of every run | | `reward.json` (`neutral`, `fair_reward`, `nop`, `world_only`, ...) |
| 6 | Evaluate | Evaluations → New | (dashboard) | `runs/evals/<id>/eval.json` |
| 7 | Oracle + gate | Oracles | `wd oracle write\|validate` | `oracles/<clone>/<task>/` |
| 8 | Variants | Variants | `wd variant make` | `variants/<clone>/staging/<id>/` |
| 9 | Review | Review | `wd review board\|audit-llm\|decide` | `reviews/<clone>/<task>.json` |
| 10 | Dataset version | Datasets | `wd dataset create\|add\|build` | `datasets/<name>/versions/<v>/manifest.json` |
| 11 | Harbor export + check | Harbor export, Datasets | `wd harbor ...`, `wd dataset export\|check` | `exports/`, `runs/harbor/<job>/` |
| 12 | Scale + RL training | – | – | phase 5 |

Step by step, with an example and what each one checks: [docs/WORKFLOW.md](docs/WORKFLOW.md).

## The dashboard

`wd dashboard` (http://127.0.0.1:8700) does everything without a terminal. Every heading, column, field and button
has a **(?)** that explains it, and **Guide and glossary** explains the ideas.

| Page | What you do there |
|---|---|
| Overview | Clones, live worlds, active runs, evaluations, world events, LLM calls and cost at a glance. |
| Make app dynamic | A six-step wizard: register a repo, start its sandbox, init, check, start a world, open the live app. |
| Clones → a clone | Processes (sandbox, world, live proxy) with start/stop/logs; Init, Check, Reset world, Fire now; start a live world; **Docker** (start/stop the Docker copy, its world, logs, live link); the learned world; task branches; tasks. |
| FEATURES.md | Upload or view a clone's FEATURES.md, see tasks per feature, generate tasks for features without any. |
| Tasks | Every task (branch, generated, variant) with whether it can run; queue runs (doer, where it runs, world, aim, busy, seed, time policy, controls). |
| Task runs | Every run; a run's page: grades before/after, static baseline, world-only, fair grade (raw → neutral → fair) with **how the verdict was decided**, reward breakdown, timeline of agent and world changes, the **change log** (every row: who, old → new, the world event behind it, undone or kept by the neutral grade), explanation, and **every file** behind the run. |
| Evaluations | New evaluation, list, one evaluation with charts: pass@1 ± SE, pass@k, pass^k curve, world effect, bands, cost. |
| Oracles | Status and gate of every oracle; write, repair, validate; one oracle's code, drafts and gate runs. |
| Harbor export | Build images, export tasks, run any Harbor agent, live log, jobs with per-trial rewards; each trial opens its evidence: raw and neutral grades per criterion, the verdict rule, timeline, change log and files. |
| Variants | Make reactive or noise variants, see their event menu and status. |
| Review | The board, and one page per task with its five stages and the decision form. |
| Datasets | Create, choose items, build versions, export dev/held-out splits, run Harbor oracle/nop, check drift. |
| Change log | A running app's own `dbchangelog`, live: every insert, update and delete, who made it (world or agent / you), old → new, filters, "only new rows from now". |
| Metrics, Jobs | World events and LLM usage by purpose and model; background jobs with logs. |

It only stops processes it started, and everything it saves stays in this folder. Its JSON API:
[driver/world_driver/dashboard/API.md](driver/world_driver/dashboard/API.md).

## Commands

| command | what it does |
|---|---|
| `wd init <clone>` | Discovers the six building blocks and maps them to processes; writes `world.yaml` (the `generated:` section only; `overrides:` is kept). Also learns write templates (each write endpoint is called once as the agent and undone), and builds the protected set from grader tasks (read-only git). `--no-learn`, `--no-protect` skip those two steps. |
| `wd check <clone> [--ui]` | Readiness check. Each process fires one real event, is read back through the clone's own GET endpoints, is checked for invariants, and is undone. `--ui` also checks it on screen through the proxy (no manual reload). Writes `readiness.md`/`.json`; failing processes are disabled. |
| `wd run <clone> --mode live\|episode [--seed N] [--duration 10m] [--speed N] [--port 9080] [--start ISO] [--instant] [--busy N] [--reply-in MIN-MAX] [--unprotected] [--llm-text/--no-llm-text]` | Live: always on. Episode: seeded, scheduled up front, recorded. `--port` also serves the proxy. `--instant` fires an episode's schedule back to back. `--busy` multiplies every rate. `--reply-in 3-8` makes people answer within 3–8 s (seeded). `--unprotected`: fully dynamic, see below. |
| `wd fire <clone> <process> [--where SQL]` | One event now, optionally aimed at specific rows. |
| `wd proxy <clone> [--port 9080]` | Live-update proxy. Open the clone through it to see changes without refreshing. |
| `wd impact <run-id>` | Which grader tasks a run's world changes touched: target / related / context (writes the run's `impact.json`). |
| `wd replay <run-id>` | Reverts to the run's exact start and re-applies its recorded operations; compares every change. |
| `wd reset <run-id> [--all]` | Undoes the run's world changes; people's own changes stay. `--all`: back to the run's exact start. |
| `wd reset <clone> [--all]` | Undoes every change the driver made (`world:*` rows); `--all` undoes every change in the clone's change log. |
| `wd status` | Registered clones, whether they are up, their world files. |
| `wd dashboard [--port 8700]` | The local web dashboard. |
| `wd llm test` | Checks the configured LLM answers with valid JSON (never shows the key). |
| `wd baseline take\|verify` | Read-only snapshots of every repo under `../dynamic-rl`, to prove nothing there changed. |
| `wd oracle list\|write\|validate <clone> [<task>\|--all]` | Reference solutions (phase 3): `write` has the LLM draft a reactive oracle and validates it, repairing it from the evidence; `validate` reruns the gate. `oracle_model` in `llm.yaml` (or `WD_ORACLE_MODEL`) picks a stronger model for drafting. |
| `wd harbor build\|export\|run <clone>` | Harbor (phase 3): `build` makes the app and world-sidecar images; `export` writes Harbor task folders to `exports/harbor/<clone>/` (tasks with a validated oracle); `run -a oracle\|nop\|<agent>` runs them with Harbor on local Docker and prints each trial's rewards. |
| `wd variant list\|make <clone> [<task>\|--all] --kind reactive\|noise` | Task variants (phase 4): `reactive` has the LLM pick one concrete event the world can produce near the task and write the new instruction and grader; `noise` reuses the task with seeded tool failures and a busier world. Then `wd oracle write` (reactive) or `wd oracle validate` (noise). |
| `wd review board\|audit-llm\|decide <clone> ...` | The review workflow: author → gate → independent solver → LLM audit (advice) → a person's decision (`decide <clone> <task> approve\|changes\|reject --by <name>`). |
| `wd dataset create\|add\|build\|export\|check` | Versioned datasets: canary GUID, public dev seeds and secret held-out seeds (only a commitment is committed), immutable versions, Harbor export of the dev or held-out split, drift check. |
| `wd world-serve`, `wd world-collect <dir>` | Inside an exported task: the world sidecar, and its evidence for Harbor's separate verifier. |

## Adding a clone

Add an entry to `clones.yaml`. Nothing else:

```yaml
rl_zocdoc:
  url: http://localhost:3101          # where the clone runs locally
  repo_path: ../dynamic-rl/rl_zocdoc  # read-only
  pack: health                        # optional, guessed if missing
  auth: none                          # or {user: ENV_VAR, password: ENV_VAR} / {key: ENV_VAR}
  agent_user_id: null                 # optional; normally from the clone's config.yaml

rl_zocdoc@tasks:                      # the same repo's code with a task branch's data
  url: http://localhost:3111
  repo_path: ../dynamic-rl/rl_zocdoc
  sandbox_ref: refs/remotes/origin/atomic-feature-tasks/zocdoc-run1-20260727-acdc50
```

Then run `wd init <clone>` and `wd check <clone>` (or use **Make app dynamic** in the dashboard). Run both while
nobody is using the clone: they call write endpoints and fire events, and undo everything after their start marker.

## Fully dynamic runs and tasks

**Protection is a choice.** By default the world never changes rows that existing grader tasks name
(`protected.json`). `--unprotected` (and the dashboard's "Fully dynamic", the default for task runs) turns that off:
the world may change anything, and the run's `impact.json` lists, for every task, how close the world came:
`target` (changed a row the task names) > `related` (a row pointing at one) > `context` (a table the task reads).

**Task sandboxes.** Branch tasks were written for the data on their `atomic-feature-tasks` branch, which can differ
from `main`'s. A registry entry `<repo>@tasks` with `sandbox_ref: <branch>` runs the repo's current code on that
branch's `data.db` (read with `git show`, never written).

**A task run** (dashboard, or `TaskRun` in `taskrun.py`):
1. grade the start state (the nop control; a task that already passes cannot measure anything);
2. start the world, fully dynamic, optionally *aimed* at the task's rows (`light` 3 events, `heavy` 60, `all` until
   nothing is left);
3. the task is done by the API agent (an LLM using the clone's own endpoints from OpenAPI, never SQL, state or
   grading endpoints), the oracle, or a person in the browser; the time policy decides how the world's clock moves;
4. grade the end state, record every agent and world change, and the fair (neutral) grade;
5. optional: the same doer with the world off (static baseline) and the world alone (world-only control);
6. a verdict (`passed`, `passed-despite-world`, `failed-because-of-world`, `failed-even-without-world`,
   `world-alone-passes`, ...), `reward.json`, and an LLM explanation with a suggested FEATURES.md edit;
7. undo everything, so the next task starts from the same state.

**FEATURES.md.** Upload one (or use the branch's); tasks are matched to features by `task_core_feature`. "Generate"
writes one task per feature in the clones' format; each is checked: the grader compiles, does not already pass,
and the rows and pages it names exist.

**Activity.** Each pack has a 24-hour activity curve in its own timezone, with a floor (default 0.2 of the busiest
hour) so a world is quiet at night but never dead. People answer direct messages, mentions and small-group
messages by replying, reacting or voting on a poll.

**Where the LLM is used.** Timing, targets and row shapes are always scripted and seeded. The LLM (only with a key)
decides how people answer the agent and, with `--llm-text`, writes the prose people post. It also drafts oracles
and variants, audits tasks, explains runs and is the API agent. Without a key, text is reused from the clone's data.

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
```

## How it works

- **Building blocks:** entity, resource, lifecycle, quantity, time window and actor, found from names plus data
  (distinct values, foreign keys, who owns which rows) and the values the backend writes.
- **Processes:** eight generic ones, written once: `arrival` (new rows from other people), `take` (someone else
  uses up a resource), `advance` (a status moves on), `drift` (a number changes), `expire` (time passes a stored
  end), `cancel` (something offered is withdrawn), `cascade` (a change spreads, e.g. a notification), `talk` (an
  LLM-backed reply).
- **The one rule:** the driver changes only what a clone stores in its database and reads back. When a value is
  computed in code (a price formula, a status derived from the time), the readiness check reports it and does not
  work around it.
- **Undo:** every clone has change-log triggers that store full old and new rows plus the rowid. The driver reverts
  from that log: delete inserts, restore updates, re-insert deletes, and can remove the log rows too, so the clone
  ends exactly where it started.
- **Labels:** the change-log rows a driver write produced, and only those, get `author = world:<actor>`
  (`world:event:<name>` for a variant's task event).
- **Determinism:** each process is a seeded Poisson stream thinned by the pack's activity curve; every event fires at
  its scheduled virtual time with per-(seed, name) random streams. Same seed, same changes; `wd replay` reproduces a
  run. With time policy `step`, same seed + same actions = an identical world log.
- **Live updates:** the proxy injects one script tag into HTML. The script polls `/__wd/version`; on a world change
  it fires `online`, `focus` and `visibilitychange`, so SWR and React Query re-fetch. Clones that turn focus re-fetch
  off get a reload instead, only when the person is idle.
- **Isolation:** one writer per clone at a time (`state/locks/<clone>.lock`); a task run refuses a sandbox whose
  change log is not empty; oracles run in their own process and reach the app only through the driver.

## Code map

`driver/world_driver/`:

| Module | Role |
|---|---|
| `cli.py` | The `wd` command line. |
| `registry.py`, `client.py`, `sqlutil.py`, `repo.py` | The clone registry and `.env`; talking to a running clone (HTTP, its SQL endpoint, the change log); read-only git facts. |
| `discovery.py`, `templates.py`, `protected.py`, `world.py`, `values.py`, `clock.py` | `wd init`: building blocks → processes, write templates, the protected set, `world.yaml`, realistic values, the virtual clock. |
| `processes.py`, `engine.py`, `text.py`, `llm.py`, `undo.py`, `runs.py`, `impact.py` | The world: the eight processes, scheduling and firing, people's text, the optional LLM, undoable writes, reset and replay, impact on tasks. |
| `readiness.py`, `proxy.py`, `live.js` | `wd check`; the live-update proxy and its injected script. |
| `tasks.py`, `features.py`, `taskgen.py`, `grade_runner.py`, `grader_shim/` | Grader tasks from branches and FEATURES.md, task generation, grading in a subprocess. |
| `taskrun.py`, `agent.py`, `fairgrade.py`, `evals.py`, `stats.py` | Task runs, the API agent, fair grading, evaluations and their statistics. |
| `oracles.py`, `oracle_api.py` | Oracles: drafting, the gate, the sandboxed runner and the API every oracle uses. |
| `harbor.py`, `world_serve.py` | Harbor images and export; the world sidecar inside a task. |
| `events.py`, `variants.py`, `review.py`, `datasets.py` | Task events and noise, variants, the review workflow, versioned datasets. |
| `dockerview.py` | The Docker copy of a clone. |
| `metrics.py`, `baseline.py`, `dashboard/` | Dashboard metrics; read-only baselines of the clone repos; the dashboard (`server.py`, `static/`). |

## Safety rules

- **Nothing under `../dynamic-rl/` is ever modified.** Only read-only git is used there (`--no-optional-locks`;
  `show`, `log`, `ls-tree`, `rev-parse`, `for-each-ref`). `wd baseline verify` proves it.
- Clones run only from disposable copies (`.sandboxes/`) or the Docker copy built from them.
- Every write the driver makes is labelled and undoable; runs end by undoing everything.
- Local only: the dashboard, proxies and Docker copies bind to `127.0.0.1`.
- Secrets: the LLM key lives only in the gitignored `.env`; it is never printed, logged, copied into files the tool
  creates, passed to oracles, or put into containers. Held-out seeds stay in gitignored `state/datasets/`.

## Tests

```bash
.venv/bin/pytest
```

The suite (`tests/`) uses a tiny local SQLite clone (`tests/fakeclone.py`), so it needs no running app and no Docker.
It covers discovery, schedule and episode determinism, replay, write templates, undo, the proxy, overrides kept on
regeneration, no-key mode, LLM parsing and caching, talk, evaluations and statistics, fair grading, oracles (static
check, sandboxed RPC, HTTP mode, the Harbor verifier contract), task events and variants, and the Docker copy's
compose file. `tests/test_live_zocdoc.py` also runs when the Zocdoc sandbox is up.
