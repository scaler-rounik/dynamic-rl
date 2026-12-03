# World Driver dashboard API

Local only: `wd dashboard` serves http://127.0.0.1:8700. JSON in, JSON out. Errors: HTTP 400/500 with
`{"error": "...", "traceback"?: "..."}`. The page is `static/index.html` (+ `app.js`, `style.css`), served at `/`
and `/static/...`. No external assets.

## Words

- **clone**: a registry entry (`clones.yaml`). Names may be `<repo>@<variant>`; `rl_zocdoc@tasks` is a *task
  sandbox*: the repo's current code with its atomic-feature-tasks branch's data, so branch tasks run on the data
  they were written for.
- **sandbox**: a disposable running copy of a clone (`.sandboxes/<name>`); api port = web port + 5000.
- **world**: the simulated other people and time (`wd run`). **Unprotected** = fully dynamic (may change rows
  grader tasks use; the impact is tracked).
- **proxy**: `http://localhost:<port>` in front of a clone; pages opened through it update live, in place.
- **task**: a grader task (task.json + grader.py + auxiliary_data.json) from a branch or generated from a FEATURES.md.
  `runnable.status`: `ok` | `partial` (some target ids/slugs missing in this DB) | `data-mismatch` (none found:
  written for other data) | `passes-at-start` | `grader-error` | `unknown`.
- **task run**: grade before → world (aimed at the task's rows) + doer (`agent` = API agent, `human` = you in the
  browser) → grade after → optional static baseline (same agent, world off) → explanation → undo everything.
  `aim`: `none` | `light` | `heavy` | `all`.
- **impact level** (how close the world came to a task): `target` (changed a row the task names) > `related`
  (changed a row pointing at one, e.g. that doctor's slot) > `context` (changed a table the task reads) > `untouched`.
- **verdict** (computed): `passed`, `passed-despite-world`, `failed-because-of-world` (static passed, dynamic failed,
  world touched the task), `failed-only-with-world`, `failed-even-without-world`, `failed`,
  `failed-world-touched-task`, `passes-before-acting`, `data-mismatch`.
- **explanation** (LLM): `{verdict, why, evidence[], features_md: {feature, source, problem, change, new_section,
  diff}}`. `diff` is a unified diff of FEATURES.md; the full suggested file is downloadable.

## Endpoints

### Clones, sandboxes, worlds
- `GET /api/clones` → `{clones: [Clone], repos: [{repo, registered, has_frontend}]}` (repos = every repo in
  ../dynamic-rl, registered or not: "make a new app dynamic" starts here).
  Clone = `{name, repo, url, api_port, web_port, sandbox_ref, pack, reachable, sandbox, world_proc, proxy,
  engine, world, branches, tasks}`:
  - `sandbox` / `world_proc` / `proxy`: a managed process `{id, kind, pid, cmd, log, started, ports, alive}` or null
    (null does not mean "not running": `reachable` says whether the clone answers; it may have been started
    elsewhere, and the dashboard never stops what it did not start);
  - `engine`: live world status (see Live engine) or null;
  - `world`: `{initialised, generated_at, category, clock, agent, processes: [{name, kind, enabled, reason}],
    overrides, readiness: {passed, total} | null}`;
  - `branches`: `{present: bool, branches: [{ref, commit, date, subject, synced}]}` (atomic-feature-tasks);
  - `tasks`: `{total, by_status: {ok: n, partial: n, ...}}`.
- `POST /api/clones/register {repo, variant?, ref?, pack?}` → `{registered, url}` (appends to clones.yaml, picks free
  ports). `ref` = a git ref whose data the sandbox uses (a task branch, e.g. one from `branches`).
- `POST /api/clones/{name}/sandbox/start {api_only?}` → `{started: Process}` or `{already_running: true, note}`.
  Takes 10 s to a few minutes (dependency install on first start); poll `GET /api/clones`.
- `POST /api/clones/{name}/world/start {unprotected=true, busy=1, reply_in?: "3-8", seed?}` → `{started}`.
- `POST /api/clones/{name}/proxy/start` → `{started, url}` (the live page link to open).
- `POST /api/clones/{name}/{sandbox|world|proxy}/stop` → `{stopped}` (only processes started here).
- `GET /api/clones/{name}/{sandbox|world|proxy}/log` → `{process, log: [lines]}`.
- `POST /api/clones/{name}/do/{init|check|reset} {ui?}` → Job (`init` = discover the world; `check` = prove each
  process changes the app; `reset` = undo all world changes).
- Docker copy (`dockerview.py`): a second copy of the clone as containers, beside the Mac copy, on its own address
  (4000 + the Mac port's last three digits, e.g. 4111 for 3111). `GET /api/clones` rows carry `docker`
  (`{up, ready, web_url, mac_url, proxy_url, world_running, services: {app|proxy|world: container}, engine}`).
  - `GET /api/clones/{name}/docker` → `{available, why, ...the same status}`.
  - `POST /api/clones/{name}/docker/up` → Job (build or reuse the clone's own image and the world image, start the
    app and the live proxy); `POST /api/clones/{name}/docker/down` → Job (remove the containers and their data).
  - `POST /api/clones/{name}/docker/world-up {busy=1, seed?, unprotected=true}` / `.../docker/world-down`
    → `{log, status}` (the live world container; no LLM inside).
  - `GET /api/clones/{name}/docker/logs/{app|proxy|world}` → `{service, log: [lines]}` (`docker logs`, last 300).

### Tasks and runs
- `POST /api/clones/{name}/tasks/sync` → Job (mirror the atomic branches' grader folders; re-check targets).
- `GET /api/clones/{name}/tasks` → `{clone, tasks: [Task], branches}`. Task = `{id, source ("branch:<b>" |
  "generated:<set>"), kind, feature, instructions, starting_url, category, criteria: [name], runnable: {status,
  missing, why?}, tables, rows: {table: [ids]}, last_run: {id, status, verdict, after, static, impact, finished_at} |
  null}`.
- `GET /api/clones/{name}/tasks/{task_id}` → `{task, files: {"task.json", "grader.py", "auxiliary_data.json",
  "check.json"?}, runs: [{id, status, verdict, finished_at}]}`.
- `POST /api/runs {clone, task_ids: [], doer: "agent"|"human", runs_on: "mac"|"docker", world: true, aim: "light", busy: 6,
  static_baseline: true, seed?: int, explain: true, controls: false, control_seconds: 20, fair: true,
  time_policy: "wall"|"paused"|"step", step_seconds: 10, think_seconds: 5}` → `{queued: [run ids]}`.
  Time policy: wall = the world runs on real time beside the doer; paused = the world waits while the model thinks
  and moves by each action's own time + think_seconds; step = each API call moves it exactly step_seconds (the same
  seed and actions give the same world log). A person always works on wall time.
  Runs go one at a time per clone. `controls` adds the world-only negative control (the nop control, the grade of
  the untouched start, is always measured).
  Refused while a live world from the dashboard runs on that clone.
- `GET /api/runs` → `{runs: [RunSummary], queue: {current: {clone: run id}, queued: {clone: [run ids]}}}`.
  RunSummary = `{id, clone, doer, world, aim, status, phase, verdict, queued_at, started_at, finished_at, error, task:
  {id, feature, source}, before, after, static (rewards 0..1 or null), impact (level), changes: {agent, world},
  eval_id, trial, seed, reward (the breakdown below), controls_on}`.
  `status`: queued | running | waiting-for-person | grading | done | failed | stopped | interrupted.
- `GET /api/runs/{id}` → the full run (see sample `run_detail.json`): `task`, `before`/`after` = `{reward,
  criteria: [{name, eval_function, score, passed, error?}], error, seconds}`, `static: {grade, agent, changes}`,
  `agent: {status, answer, steps, seconds}`, `steps: [{attempt: dynamic|static, n, at, tool, call, status, detail,
  result}]`, `events: [{at, wall, process, status, actor, target, note, attempt}]` (the world's events during the
  run), `changes: {agent, world, by_table: [{who, table, op, n}]}`, `impact: {level, count, hits: [{table, op, key,
  actor, at, event, changed, level, via?}]}`, `verdict`, `explanation`, `world_run_id`, `aimed_events`, `undo`,
  `phase` (a sentence saying what is happening now), `controls: {nop: {grade, passes}, world_only?: {grade, changes,
  impact, seconds, world_run_id, passes}}`, `reward` = the labelled rewards, also written to
  `runs/tasks/<id>/reward.json` (Harbor's flat format): `{reward, success, criteria, goal_static, adapted, nop,
  world_only, controls_ok, gated_reward}` (numbers or null; see `taskrun.reward_breakdown`). Steps and events carry
  `attempt`: dynamic | static | world-only. Verdict `world-alone-passes`: the world-only control passed.
  Phase 2 (fair grading, see `fairgrade.py`): `neutral: {grade, undone, kept, errors}` (the grader with the world's
  changes undone, except rows the agent built on), `fair: {reward, void, verdict, why, raw, neutral, static,
  exhausted: [process], met_world: {met, hits, before_first_write, first_agent_write}, collateral: {expected_tables,
  side_effect_tables, unexpected: [{table, op, n}], ok}, policy}`; `reward` adds `neutral, fair_reward, void,
  no_collateral, met_world, adapted_to_change`; `time_policy, step_seconds, think_seconds, world_summary:
  {policy, virtual_elapsed_s, events, checksums}` (driven worlds); steps carry `world_s` (the world clock after the
  action, driven worlds).
- `POST /api/runs/{id}/grade` (a human run: "I am done, grade it now"), `POST /api/runs/{id}/cancel`.
- `GET /api/runs/{id}/features.md` → the suggested FEATURES.md (download).

### Evaluations (k runs per task, statistics)
- `POST /api/evals {clone, task_ids: [], runs_on: "mac"|"docker", k: 5, aims: ["light"], busy: 6, base_seed?: int,
  static_baseline: true,
  controls: true, control_seconds: 20, explain: false, name?: str, time_policy: "wall", step_seconds: 10,
  think_seconds: 5}` → `{eval: id, runs: n}`. Queues tasks × aims × k
  task runs (trial-major order); trial i of every task uses seed base_seed + i; controls run in trial 1 of each task
  and aim. Needs an LLM key (the API agent).
- `GET /api/evals` → `{evals: [{id, name, clone, created_at, k, aims, busy, base_seed, static_baseline, controls,
  status, progress: {total, done, active, no_result}, tasks, cost, time_policy, headline: {aim: {pass1, se,
  pass_hat_k, pass_at_k, static_pass1, valid, checked, fair_pass1, voids}}}]}`.
- `GET /api/evals/{id}` → the report: settings, `status`, `progress`, `cost: {calls, input, output, cost,
  by_purpose}`, `per_aim: {aim: {dynamic, static, fair (+ voids, collateral), dynamic_valid_only (aggregates: {tasks, runs, pass1, se, pass_at_k,
  pass_hat_k, pass_hat_curve, bands}), world_effect, controls: {checked, valid, nop_passes, world_only_passes},
  tasks: [{task_id, feature, dynamic, static (per-task stats: {n, successes, pass1, se, mean_reward, pass_at_k,
  pass_hat_k, pass_hat_curve, band}), world_effect, controls: {nop, world_only, valid}, impact, verdicts, trials}]}}`,
  `trials: [...]`. `?download=1` returns it as a file. Statistics: see `stats.py`.
- `POST /api/evals/{id}/cancel` → `{cancelled: n}` (queued and running runs of it).
- `GET /api/nav` → `{active_runs, running_evals, oracle_jobs, harbor_ops, phase4_ops}` (sidebar badges).

### Oracles: reference solutions (phase 3)
- `GET /api/oracles?clone=` → `{clone, clones, reachable, llm, gate (defaults), counts: {status: n}, rows: [{task_id,
  feature, runnable, status: none|draft|failed|validated|changed, rounds, validated_at, gate: {passed, static, nop,
  world_only, dynamic_pass, dynamic_runs, voids, met_world}, drafted_by, why, job (active job or null)}],
  jobs: [{id, mode, clone, task, status, phase, rounds, runs, result}]}`.
- `GET /api/oracles/{clone}/{task}` → `{task, oracle: {status, source, sha256, model, rounds, gate: {passed, checks,
  why, static, nop, world_only, dynamic_pass, dynamic_runs, voids, met_world, runs: [{run_id, aim, seed, raw,
  neutral, fair, verdict, void, met_world}], config, evidence}}, jobs, exports}`.
- `POST /api/oracles/{clone}/write|repair|validate {task_ids?: [], all?: bool, skip_validated?: bool, rounds: 3,
  aims: ["light","heavy"], seeds: 2, policy: "step", base_seed: 1000}` → `{queued: [job ids], skipped}`. Jobs run
  through the clone's task queue (one at a time). write/repair need the LLM; validate does not.
- `POST /api/oracles/{clone}/{task}/run {world, aim, busy, seed, controls, time_policy}` → `{queued: [run id]}`: one
  TaskRun with doer "oracle". `POST /api/runs` also accepts `doer: "oracle"`.
- `GET /api/oracles/jobs/{id}` → the job record (rounds with each draft's result, the gate, the runs).

### Harbor export (phase 3)
- `GET /api/harbor?clone=` → `{clone, clones, installed, docker, images: {app, world: {tag, id, present}},
  exports: [{folder, path, name, task_id, aim, seed, time_policy, has_solution}], dataset_dir, jobs: [Harbor job
  results], op (the current/last operation with its log), validated (tasks with a validated oracle), oracles}`.
- `POST /api/harbor/{clone}/build|export|run|lint` → `{started}`; runs in the background, one operation per clone;
  follow it in `GET /api/harbor` → `op`. Bodies: export `{task_ids?: [], all?: bool, seed: 1000, aim: "light",
  busy: 6, policy: "step", lint: true}`; run `{agent: "oracle"|"nop"|<any Harbor agent>, model?, k: 1,
  concurrency: 3, include?: [task name globs]}`.
- `GET /api/harbor/jobs/{job}` → `{job, dir, n, mean_reward, errors, trials: [{trial, task, agent, rewards
  (reward.json), verdict, why, error, exception}]}`.

### Variants, review, datasets (phase 4)
Background operations (variant drafting, LLM audits, dataset builds/exports/Harbor runs) run one at a time per key and
are shown as `op: {op, status, started, finished, error, result, log}`.
- `GET /api/variants?clone=` → `{clone, clones, reachable, llm, noise_default, op, variants: [{id, kind, base, title,
  pattern, events, noise, author, created_at, check, oracle, why, gate, review: {status, band, solver}}], bases:
  [{task_id, feature, oracle, rows, variants: {kind: n}}]}`.
- `GET /api/variants/{clone}/menu/{task}` → `{task_id, menu: [event menu items], trace: [the base oracle's calls]}`.
- `POST /api/variants/{clone}/make {kind: "reactive"|"noise", task_ids: [], tool_failures?, busy?}` → `{started}`;
  `POST /api/variants/{clone}/delete {id}` → `{deleted}` (the variant and its oracle).
- `GET /api/review?clone=` → `{clone, clones, llm, op, order, counts: {status: n}, bands: {band: n}, rows: [{task_id,
  kind, base, title, status, stage, author, gate, solver: {runs, passes, by}, band, difficulty, llm_audit, audits}]}`.
- `GET /api/review/{clone}/{task}` → `{task (with variant), grader_py, criteria, oracle (with source), base, review,
  runs (independent solver runs), hashes (what an approval covers)}`.
- `POST /api/review/{clone}/decide {task_id, decision: "approve"|"changes"|"reject", by, notes}` → `{audits}`;
  `POST /api/review/{clone}/audit-llm {task_ids?: [], all?: bool}` → `{started}`.
- `GET /api/datasets` → `{datasets: [summary], clones, defaults}`; `POST /api/datasets {name, title, description,
  min_status}` → `{name, canary}`.
- `GET /api/datasets/{name}` → `{name, title, description, canary, seeds, min_status, items, item_rows (with review
  status and band), versions: [{version, created_at, counts, changes, notes, exports: {dev|heldout: {tasks,
  problems, dir}}}], op, harbor}`; `GET /api/datasets/{name}/versions/{version}` → the frozen manifest.
- `POST /api/datasets/{name}/items {add?: [{clone, task_id}], add_all?: [{clone, filter: "awaiting-audit"|"approved"|
  "validated"}], remove?: [{clone, task_id}]}` → `{items}`; `.../build {version?, notes}`, `.../export {version?,
  split: "dev"|"heldout", lint?}`, `.../run {version?, split, agent, k?, concurrency?, model?}` → `{started}`;
  `.../check {version?}` → `{ok, drift, world_changed, canary_missing}`.

### FEATURES.md
- `GET /api/clones/{name}/features` → `{source ("upload <file>" | "branch <b>" | null), uploads: [names],
  unmatched_tasks, features: [{uuid, group, title, tables, apis, tasks: [task ids], suggestions: [{run_id, verdict,
  problem, change, diff, finished_at}], text}]}`.
- `POST /api/clones/{name}/features {text, filename}` → `{saved, features}` (upload; becomes the current source).
- `POST /api/clones/{name}/features/generate {titles?: [feature titles]}` → Job (LLM writes one task per feature,
  each checked: compiles, does not already pass, targets exist).
- `GET /api/clones/{name}/features/suggested` → `{source, applied: [{feature, run_id}], diff, text}`: the current
  FEATURES.md with the newest suggestion applied per feature. `?download=1` → the file.

### Metrics, jobs, world runs
- `GET /api/metrics` →
  - `llm: {total: {calls, errors, input, output, cost_usd_estimate, estimated_tokens, latency_p50, latency_p95},
    by_purpose|by_model|by_clone: {key: {calls, errors, input, output, cost}}, by_day, recent: [{at, purpose, model,
    clone, run, run_kind, latency_s, input, output, estimated, cost, error}], prices_per_mtok}`
    (purposes: talk, text, agent, explain, taskgen; cost is an estimate);
  - `world: {runs: [{run_id, clone, mode, protect, seed, busy, started, events: {ok, noop, failed}, world_changes,
    impact, ended, task_run}], status, by_kind, by_process: {process: {status: n}}, by_clone, recent: [event]}`;
  - `live: [LiveEngine]`; LiveEngine = `{run_id, clone, mode, pid, protect, busy, seed, updated_wall, elapsed_s,
    virtual_now, fired, by_process, paused, scheduled_total, scheduled_left, upcoming: [{in_s, process, id}],
    talk_queue: [{in_s, person, process, id, message}], talk_waiting, impact: {target, related, context, untouched}}`
    (upcoming = queued world events; talk_queue = replies people will send);
  - `queue: {snapshot, active: [{id, clone, status, phase, task, doer}], queued_ids}` (task runs for agents);
  - `tasks: {by_clone: {clone: {"never-run": n, "run-before": n, "not-runnable:<status>": n}}, verdicts, runs}`
    (what is not queued, and why);
  - `processes: [Process]`, `jobs: [Job summary]`.
- `GET /api/jobs` → `{jobs: [{id, title, clone, status (running|done|failed), started, finished?, result, last}]}`;
  `GET /api/jobs/{id}` → the job with `log: [lines]`.
- `GET /api/world-runs/{run_id}` → `{meta, status?, impact?, events: [last 300]}`.
