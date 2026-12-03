# World Driver: progress

> Resume rule: re-read `docs/TASK.md` (the user's brief) and this file, run `.venv/bin/wd baseline verify`,
> then continue from the first unchecked item. Update this file at each milestone and commit.

## Ground rules in force
- Nothing under `~/codingplayground/dynamic-rl/` is ever modified. Use read-only git with `--no-optional-locks`.
- Clones run only from `.sandboxes/<clone>` via `scripts/sandbox.sh <clone> <api> <web>`.
- Commits here are made by the agent at each milestone, as the user asked. Remote (2026-12-03, the user's request,
  replacing the brief's "no remote, never push"): `origin` = https://github.com/scaler-rounik/dynamic-rl.git.
- LLM key: only in the gitignored `.env`.

## Milestones
- [x] M0 survey + baselines (`SURVEY.md`, `.baselines/`)
- [x] M1 scaffold, CLI skeleton, packs, schema, registry, client, undo
  - live undo test on Zocdoc passes
- [x] M2 discovery, `world.yaml`, fingerprint (Zocdoc; Slack after the user's `pnpm reset` DB)
- [x] M3 write templates, change labelling (`undo.Writer`), protected set
  - Zocdoc: 14 templates learned and 11 skipped with reasons; 24 tasks → 19 protected rows
- [x] M4 engine: live, episode, recording, reset, replay, fire
  - Zocdoc episode seed 42 ×2 gives identical per-table checksums; replay gives 0 mismatches
  - live mode at speed 60 works; reset brings the change log back to 0
- [x] M5 live-update proxy + human demo on both clones
  - proxy done (`wd proxy`, `wd run --port`); pytest covers pass-through and injection
  - Zocdoc demo (`scripts/ui_demo.py rl_zocdoc`, `clones/rl_zocdoc/demo.yaml`):
    - slots tile 5→3 in 1.3 s; bell 2→3 in 1.8 s; no reload; screenshots in `runs/demo-rl_zocdoc-*`
  - Slack demo (`clones/rl_slack/demo.yaml`): new message, unread 17→18, presence away→active
- [x] M6 readiness check + `readiness.md` (+ `--ui`)
  - Zocdoc: 5/5 processes pass through the API (exact diffs), and 5/5 on screen through the proxy with no reload;
    `clones/rl_zocdoc/readiness.md`
  - A missing target is set up the way the agent would (a learned write template, undone afterwards);
    time-gated processes fire at their due time
  - Slack: 3/14 via API (others honestly invisible to the agent or covered by the real clock)
- [x] M7 LLM layer + talk
  - `llm.yaml` (openai `gpt-4.1-mini`; key only in `.env`); `wd llm test` answers valid JSON in about 2 s
  - text source `llm`: episode text generated up front and cached by (seed, event id); a real LLM review on Zocdoc worked
  - `talk` discovered from data (message table + container with membership + optional mentions), on only with an
    LLM; tested end to end with a fake LLM (DM + mention, only the replier's own conversation is shown)
  - Slack talk live: agent DM → Jennifer replied via gpt-4.1-mini about 30 s later, seeing only that DM
- [x] M8 generality pass + `REPORT.md` (all 8 other clones init+check without errors; table in REPORT.md)

## Industry-standard tasks (research: `docs/research/INDUSTRY_STANDARD_TASKS.md`, roadmap §5.4)
- Snapshot before phase 1: tag `snapshot/pre-phase1-2026-12-02` (commit 9c0500a) and a full copy in
  `../scaler-worlds-snapshots/2026-12-02-pre-phase1/` (no `.env`, `.venv`, `.sandboxes`).
- [x] Phase 1: controls + statistics (2026-12-02)
  - negative controls in `TaskRun`: nop (the start grade) and world-only (the same world alone, `control_seconds`);
    verdict `world-alone-passes`; every run writes `reward.json` (Harbor's flat format, `reward_breakdown`)
  - evaluations (`evals.py`): tasks × aims × k runs, trial i uses seed base + i for every task, controls in trial 1;
    statistics in `stats.py`: pass@1 ± SE (binomial per task, clustered across tasks), pass@k, pass^k (+ curve),
    static vs dynamic world effect, difficulty bands, valid-only numbers, LLM cost per evaluation
  - dashboard: Evaluations pages (new, list, one evaluation with charts), controls + reward breakdown on run pages,
    a (?) on every heading, column, field and button (`static/help.js`), Guide and glossary page, revamped look
  - tests: `tests/test_evals.py`; verified end to end on rl_zocdoc@tasks (2 tasks × k=2)
  - not done yet: the full "Zocdoc's 24 tasks × k=5" evaluation (about 2 hours of runs; start it from Evaluations)
- [x] Phase 2: fair dynamic grading + time policies (2026-12-02)
  - `fairgrade.py`: neutral grade (the world's changes undone in the sandbox, except rows the agent built on; the
    run's final undo still restores the start), void runs (an aimed take process ran out while the agent worked,
    and the agent passes with the world off), collateral (C_expect / C_allow on the agent's changes only),
    met_world (causality: the world changed the task's rows before the agent's first write)
  - time policies in `TaskRun`: wall / paused / step; the engine's new driven mode (`begin`, `advance`, `end`)
  - reward.json adds neutral, fair_reward, void, no_collateral, met_world, adapted_to_change; evaluations report
    fair pass@1 and voids; dashboard: Fair grade card, time policy fields, help texts, guide section
  - tests: `tests/test_fairgrade.py` (neutral undo, verdicts, collateral, causality, driven replay);
    live: `scripts/replay_check.py rl_zocdoc` → same seed + same action = identical world log (7 events, same
    checksums), another seed differs, 0 changes left
  - the Zocdoc graders check by provider (any draft for that doctor), so booking another free slot already passes;
    when the world takes every slot (aim all) the run is now void instead of an agent failure
  - live on rl_zocdoc@tasks (`scripts/fair_check.py`, booking done by hand through the API, no LLM):
    aim heavy → the world changed 80 of the task's rows first, another free slot booked: raw 1.0, neutral 1.0
    (80 world changes undone), fair pass, adapted_to_change 1; aim all → no slot left: raw 0.0, fair void
    (take:appointment_slots.is_booked ran out); every run undone with 0 errors
  - only "take" processes running out can void a run (a cancel process running out is reported, not used);
    FEATURES.md table lists are filtered to real tables; a person's run orders causality by the change log
- Evaluation of Zocdoc's 24 branch tasks × k=5 (2026-12-02, `runs/evals/20261202-164323-rl_zocdoc@tasks`):
  the OpenAI key started answering 401 at 17:24 (trial 3); 57 of 120 runs could not run the agent.
  Fixed: a run whose LLM fails is "no result" (error_kind llm), not a 0; an evaluation stops its queued runs when
  the LLM stops answering; `POST /api/evals/{id}/resume` (button "Rerun runs without result") reruns them with
  the same seeds. With 63 valid runs: pass@1 77.8% ± 8.2 (world on), 75.7% (world off), 24/24 tasks valid
  (both controls 0). pass^5 needs the 57 reruns, which need a working key in `.env`.
  Rerun with a new key (19:01-19:31): all 120 runs have a result. World on: pass@1 76.7% ± 8.5, pass@5 83.3%,
  pass^5 75.0% (curve 76.7 / 75 / 75 / 75 / 75); world off: pass@1 75.8%; fair pass@1 75.0% over the 57 runs graded
  by phase 2 code (0 voids); 24/24 tasks valid; bands: 18 easy, 2 hard, 4 unsolved. LLM cost $1.02 in all.
  Not easy: Remove a saved practice 0/5, Rate a completed appointment 0/5, Set insurance (search picker) 0/5, Update
  sex 0/5 (2/5 with the world off), Confirm a booking 1/5, Update insurance on a booking draft 1/5.
- [x] Phase 3: reactive oracles + `wd export harbor` (2026-12-02)
  - `oracles.py` + `oracle_api.py`: a reference solution is a small Python program, `solve(api) -> str`, that does
    the task through the app's API as the signed-in user and reacts to what the world changed. It runs in its own
    process (static check: allowed imports only, no files/eval/dunders; no inherited secrets) and reaches the app
    only through the driver over a JSON-line RPC, so every call is a recorded step that moves a driven world's clock
    (TaskRun doer "oracle"). In Harbor the same file talks HTTP to the sidecar (APP_URL).
  - drafting: the LLM gets the task, its grader, the API catalog, details of the endpoints past runs used and of
    those that match the task's tables, the world's processes near the task, and the shortest passing agent run.
    Repairs get the grader's criteria, the oracle's calls, its error and the docs of the endpoints it called.
    Rule learned live: the task's rows exist at the start, so "not found" means a wrong query, never "already done".
    `oracle_model` (llm.yaml) / `WD_ORACLE_MODEL`: a stronger model for drafting only.
  - validation gate (`OracleJob`, through the clone's task queue): world off 1.0; world on a fair pass at every
    aim (light, heavy) x 2 seeds, time policy step (void allowed); nop and world-only < 1. Repair up to 3 drafts.
  - Zocdoc: all 24 branch tasks validated (static 1.0, nop 0, world-only 0, world on 4/4 each). 19 with gpt-4.1-mini
    on the first pass (15 on the first draft); fb0c5ccb after the drafter learned endpoint docs; 1c39576d and 3731db82
    needed gpt-4.1 (mini kept sending status=completed to a list that accepts upcoming|past|all, and kept concluding
    "already not saved"). The oracle solves the 4 tasks the LLM agent never solved, so those were agent errors.
  - `harbor.py` + `world_serve.py`: `wd harbor build` (app image = the clone's backend built like its own
    Dockerfile's backend stage, branch data.db, no frontend/tiles; world image = this driver), `wd harbor export`
    (instruction.md, task.toml schema 1.4 with world seed/aim/policy/image ids/hashes, compose: app on an internal
    network, world sidecar = the agent's only way to the app (blocks plumbing endpoints, moves the clock per call),
    main = the agent; solution = the validated oracle; separate verifier: `[[verifier.collect]]` runs
    `wd world-collect /evidence` in the world container after main is stopped, tests/grade.py grades raw + neutral
    with the task's own grader and applies the fair verdict; reward.json numbers only), `wd harbor run`.
  - Harbor 0.27.0 in `.venv-harbor` (never global). All 24 exported Zocdoc tasks: `harbor lint` clean;
    `harbor run -a oracle` 24/24 reward 1.0 (0 errors, 5 min 16 s at 3 concurrent); `harbor run -a nop` 24/24
    reward 0.0 (the world-only control under Harbor). Example trial (booking): environment up in 65 s, 11 world
    changes, 9 on the task's rows before the oracle's first write, each call moved the world 10 s, neutral undid 11,
    verdict pass.
  - dashboard: Oracles page (status, gate, write / repair / validate, jobs), one-oracle page (code, drafts, gate runs),
    Harbor page (build, export, run any Harbor agent, live log, jobs with per-trial rewards), doer "oracle" in the run
    panel, help texts for all of it, Guide section; assets are version-stamped so a browser never runs a stale app.js.
  - tests: `tests/test_oracles.py` (static check, RPC isolation + reactivity, HTTP mode, verifier contract on
    collected evidence incl. void / relied-on-world / missing evidence, verdict parity with fairgrade, sidecar token).
  - first image build took ~48 min: deb.debian.org served the compiler at a few hundred KB/s (greenlet is a git
    dependency and compiles); the layers are cached now.
  - not done here: Harbor runs with LLM agents (claude-code, codex...: their own keys); pushing images to a registry
    for remote sandboxes (phase 5); mutation tests and an exploit-agent pass from the gate in research §5.3(d).
- [x] Phase 4: dynamic task authoring (event-reactive and noise variants) + review workflow (2026-12-03)
  - `events.py`: task events (a world process pinned to a row / fixed values, fired right after the doer's n-th call
    or at a virtual time; fire with the world off too; labelled `world:event:<name>`, so the change log's undo, the
    proxy and replay treat them as driver writes while fair grading never undoes them nor counts them as the world)
    and noise (seeded 503 tool failures per call, busier world). Wired into TaskRun, the Harbor sidecar (env
    WD_EVENTS / WD_NOISE / WD_TASK_ROWS), the agent and the oracle RPC; oracle_api retries 429/502/503/504.
  - `variants.py`: variants stored in `variants/<clone>/staging/<id>/` (the clones' graders look tasks up under
    staging/), listed with the clone's tasks (source `variant:<kind>`, graded with the base task's grader package).
    reactive: the LLM (variant_model, gpt-4.1) gets the base task, its grader, its FEATURES.md section, the app's
    endpoints, the base oracle's calls and an *event menu* (concrete events the world can make near the task's rows:
    rows to take/cancel/advance, containers a new message/review would land in and who may write it) and writes the
    instruction + grader; noise: the base task unchanged + noise settings, the base oracle copied to validate.
  - gate for variants: the task events fire in every run; a reactive variant must also fail a *static oracle* (the
    base oracle's calls recorded with the world off and replayed blindly), research §5.3 d.4. The same replay runs as
    a cheap pre-check before any oracle is drafted ("not reactive" variants are dropped).
  - `review.py` + `reviews/<clone>/<task>.json`: author → gate → independent solver (agent/human fair passes) → LLM
    spec/cheat audit (advice) → a person's decision (approve / changes / reject, with the hashes it covered:
    "changes-since-approval" when a file changes later). Bands from the newest evaluation (fair pass rate);
    unsolved with a validated oracle = "hard (oracle only)".
  - `datasets.py`: `datasets/<name>/dataset.json` (canary GUID, dev seeds, items, min review status), immutable
    semver versions `versions/<v>/manifest.json` (per-item hashes, review, band, events, seed; worlds, images;
    held-out commitment sha256(salt+seeds), the seeds themselves in gitignored `state/datasets/`), Harbor export
    of the dev or held-out split with the canary stamped in every file but instruction.md, `check` for drift.
  - dashboard: Variants, Review (board + one-task page with the five stages and the decision form), Datasets
    (create, items, build, export, Harbor oracle/nop runs, check), version page; help texts; Guide section.
  - CLI: `wd variant list|make`, `wd review board|audit-llm|decide`, `wd dataset create|add|build|export|check`.
  - client: fresh HTTP connections after a 5xx (Signal's DELETE of a 50k-message chat crashes the handler and
    drops the connection); SQLite "database is locked" is retried (a transient busy error; the statement did not run).
  - safety (after an incident, below): a task run refuses to start on a sandbox whose change log is not empty
    (`DirtySandbox`), and holds a per-clone file lock (`state/locks/<clone>.lock`) so runs from the dashboard, CLI
    jobs and scripts never interleave; variant drafting reads the app under the same lock. `wd reset <clone> --all`
    undoes every change in a clone's change log.
  - Signal: `rl_signal@tasks` (Signal's code + the task branch's data, API only, :8121), `wd init` (7 processes;
    3/6 pass readiness: message, conversation and story arrivals), Harbor app image (12 min, cached apt layers).
  - Results (the dataset `dynamic-zocdoc-signal`):
    - Zocdoc: 24 base oracles (phase 3) + 1 reactive variant (another patient books the slot the agent just read,
      right after it read it) + 6 noise variants, all gated. Most Zocdoc tasks only touch the patient's own rows,
      which no world process changes: 19 tasks had an empty event menu; 4 drafts were dropped by the replay
      pre-check (not reactive), 2 asked for something the API cannot do (reply to a review: deleted), 1 never parsed.
    - Signal: 18/18 base oracles gated; 6 reactive variants gated (wait-and-use: the poll options, the group
      description, the mute length, the emoji, the disappearing-message timer and a text to copy all come from a
      message that arrives mid-task); 6 noise variants. 20 drafts were dropped by the replay pre-check (mostly
      "notice the message and carry on"), 6 more because no working oracle could be written (5 failed with the
      world off, 1 failed the gate).
    - Evaluations (API agent gpt-4.1-mini, k=3, aim light, step): Zocdoc variants 7/7 at 3/3 (controls valid);
      Signal 27 items: fair pass@1 64.2%, pass^3 48.1%, bands 18 easy / 3 medium / 6 unsolved, 27/27 controls
      valid, $0.58; the 3 later reactive variants: 0/3, 1/3, 3/3. Reactive variants are harder than their base
      task (group description from Emily's message 0/3 vs the plain task 3/3; mute length 2/3 vs 3/3).
      Noise at 10% failed 4 of 52 calls on Zocdoc; the agent retried and passed every time.
    - LLM audit (gpt-4.1, advice): 57 ok, 4 concerns, all in the original branch graders (legal name checks only
      the first name, mailing address only the ZIP, the quoted reply not its text).
    - Versions: 0.1.0 (Zocdoc, 31 items; harbor oracle 31/31 = 1.0, nop 31/31 = 0.0), 1.0.0 (61 items: 31 Zocdoc +
      30 Signal; 42 base, 7 reactive, 12 noise; 44 easy, 4 medium, 13 hard-but-oracle-solvable; review: 51
      awaiting audit, 10 awaiting an independent solver; harbor lint 61/61, oracle 61/61 = 1.0, nop 61/61 = 0.0,
      0 errors), 1.0.1 (metadata only: one band; chosen as a patch automatically). Held-out split exported; no
      held-out seed appears in any file but the world container's env. Canary in every file but instruction.md.
    - No item is approved yet: approving is a person's decision (Review page or `wd review decide`).
  - Incident (2026-12-02 22:29-22:36): drafting Signal variants while a gate ran on the same sandbox made SQLite
    answer "database is locked"; five runs failed and their undo failed too, leaving 58 changes (14 conversations,
    messages, the "Design — Eng" group renamed). Everything Signal validated after that was redone on a restored
    sandbox (the branch's data.db copied again): 15 base gates re-run (all passed), 5 variants drafted from the
    dirty data deleted and redrafted. The lock and the clean-start guard above make this impossible to miss now.
  - Not done: no person has audited any item; Zocdoc's reactive yield is low (its world has no messaging);
    `exports/` and the images stay local (phase 5: registry, remote sandboxes).
- [ ] Phase 5: scale + RL

## Running sandboxes (local only)

| clone | api | web | how |
|---|---|---|---|
| rl_zocdoc | 8101 | 3101 | `scripts/sandbox.sh rl_zocdoc 8101 3101`; proxy `wd proxy rl_zocdoc --port 9080` |
| rl_slack | 8102 | 3102 | `scripts/sandbox.sh rl_slack 8102 3102 ../dynamic-rl/rl_slack/backend/data/data.db`; proxy `wd proxy rl_slack --port 9081` |
| rl_signal@tasks | 8121 | – | `SANDBOX_REF=refs/remotes/origin/atomic-feature-tasks/signal-29th-june-20260629-45218d API_ONLY=1 scripts/sandbox.sh 'rl_signal@tasks' 8121 3121` (Signal's code, the task branch's data; API only) |
| others | 8103–8110 | – | `API_ONLY=1 scripts/sandbox.sh <clone> <api> <web>` (started and stopped by scripts/generality.py) |

### Docker copies (dashboard: a clone's page → Docker; `dockerview.py`), added 2026-12-03

A second copy of a clone as containers, beside the Mac copy (which keeps running untouched). Compose project
`sw-<clone>`: `app` = the clone's own image from its own Dockerfile (website + API behind nginx; sandbox copy's
committed code via `git archive`, the task branch's data.db via `git show`), `proxy` = `wd proxy`, `world` =
`wd run --mode live --no-llm-text` (off until started). Own ports: app 4000 + the Mac port's last three digits
(rl_zocdoc@tasks → 4111), proxy 9200+. Task runs and evaluations choose `runs_on: mac | docker` (default mac);
a Docker run reaches only the Docker copy's address (`registry.client_of(entry)`). Stop = `down -v` (fresh data next
time). Verified on rl_zocdoc@tasks: oracle run on Docker passed-despite-world (world 10 changes, agent 1); the Mac
copy received 0 requests during a Docker run. Tests: `tests/test_dockerview.py`.

| clone | Docker app | live proxy | image |
|---|---|---|---|
| rl_zocdoc@tasks | 4111 | 9200 | `scaler-worlds/site-rl-zocdoc-tasks:97e9bbb234a0-aedff4ee` (5 GB) + `world-rl-zocdoc-tasks:d83acfc6cb93` |

## Open questions to the user
- None blocking. The Slack DB came from the user's own `pnpm reset` in rl_slack (rl_slack re-baselined after it).
  With the real Drive DB, re-run `wd init rl_slack` (protected rows will then resolve).

## Decisions
- live.js fires `online` + `focus` + `visibilitychange`. SWR skips focus revalidation while it thinks it is offline (a
  background tab can leave it there), and `online` also triggers SWR / React Query reconnect re-fetches.
- Protection by parent row (a protected provider's slots) applies only to `take`, and never through the agent's own row.
- Events fire at their *scheduled* virtual time. Values written never depend on wall time or tick jitter.
- The activity curve thins each process's Poisson stream. Picking an awake person only decides *who* acts.
- Running-clock clones (Slack): an episode's virtual start defaults to the clone's now. For byte-identical
  reruns pass `--start <ISO>` (the start is recorded in meta.json, and replay does not depend on it).
- A new child row bumps its parent's matching `<child>_count` (generic rule: review → providers.review_count).
- "Owned by the agent" is decided per row: a table is the agent's own only if every row's owner column is the agent.
  Other people act on the agent's rows only through a linked counterparty (e.g. a provider cancels the agent's appointment).
- Status values come from the DB plus string literals the backend writes near that table's model (±5 lines).
  The change log is cleared at every clone start, so it rarely has history.
- When no other person rows exist (Zocdoc has one patient), other people exist only as labels (`world:patient-<n>`).
- `revert(..., purge=True)` also deletes the change-log rows of both the original and the undo, so the log returns to its marker.
- Phase 4: task events are labelled `world:event:<name>` (not a new author prefix), so the undo, proxy and replay
  code keeps working; only fair grading tells them apart (`fairgrade.is_world` excludes them, `is_agent` is the
  third class).
- Phase 4: an event fires "after the doer's n-th API call" by default, not at a virtual time: the same moment in
  every time policy, and right between the doer's read and its write (stale-read). A person gets 30 s per call.
- Phase 4: the adaptation check uses a *static* oracle (the base oracle's calls, recorded with the world off and
  replayed blindly); the phase 3 oracles are reactive themselves, so running one on a variant proves nothing.
- Phase 4: reactive variants are drafted with `variant_model` (gpt-4.1): gpt-4.1-mini kept writing "notice the
  message and carry on" variants and gave the event's content away. Rejected drafts are fed back to the next draft.
- Phase 4: the dataset `dynamic-zocdoc-signal` takes items that are "gated" (validated oracle), with every item's
  review stage in the manifest, so the hard tasks no agent has solved yet stay in (flagged awaiting-solver). A
  person's approval is recorded per item; an approved-only version can be cut from the same working set.
- Phase 4: held-out seeds live only in gitignored `state/datasets/<name>/heldout.json` (mode 600); a version holds
  their count and sha256(salt + seeds). A held-out export carries the seed only in the world container's env.

