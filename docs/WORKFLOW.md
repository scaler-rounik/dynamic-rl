# The workflow, start to end

Twelve steps in four stages, followed with one example: the Zocdoc task copy `rl_zocdoc@tasks` and the task
**"Book Dr. Yazd's first available slot"** (`05e9ded4`). Each step lists its dashboard page
(`wd dashboard` → http://127.0.0.1:8700), its command, and where its output is saved. Words are explained in
[CONCEPTS.md](CONCEPTS.md); output files in [OUTPUTS.md](OUTPUTS.md).

```
1 Set up the world          sandbox copy ─▶ learn the world ─▶ readiness check
2 Run and grade (ph. 1-2)   run a task ─▶ fair grade + controls ─▶ evaluate (k runs, pass rates, bands)
3 Make tasks (ph. 3-4)      oracle + gate ─▶ variants (reactive, noise) ─▶ review
4 Ship (ph. 4, then 5)      dataset version ─▶ Harbor export + check ─▶ (phase 5: scale, RL training)
```

## Stage 1: set up the world (once per clone)

### 1. Sandbox copy
Run the clone from a disposable copy, never from its repo (its own `run.sh` writes into the repo).

- Dashboard: **Clones** → the clone → Processes → **Start** (or **Make app dynamic**, step 2).
- Command: `scripts/sandbox.sh rl_zocdoc@tasks 8111 3111` with `SANDBOX_REF=<task branch>` (see
  `clones.yaml`); `API_ONLY=1` for the backend only.
- What happens: `git clone --local` of `../dynamic-rl/rl_zocdoc` into `.sandboxes/rl_zocdoc@tasks/`, the task
  branch's `data.db` copied in with read-only `git show`, then the API (uvicorn) and website (`next dev`) start.
- Optional: a **Docker copy** beside it (Clones → the clone → Docker → **Start in Docker**), see
  [DOCKER.md](DOCKER.md).

### 2. Learn the world
- Dashboard: Clones → the clone → **Init**. Command: `wd init rl_zocdoc@tasks`.
- What happens: reads the clone's tables, data and OpenAPI; finds who the agent is (`patient_users.id = 1`), the
  clock (frozen at 2026-07-23), the other people and the processes (`take:appointment_slots.is_booked`,
  `cancel:appointments.status`, `arrival:provider_reviews`, ...); learns how the app itself writes rows (each write
  endpoint called once as the agent, then undone).
- Saved: `clones/rl_zocdoc@tasks/world.yaml` (`generated:` rewritten; `overrides:` yours, always kept),
  `templates.json`, `protected.json`, `fingerprint.json`.

### 3. Readiness check
- Dashboard: Clones → the clone → **Check** (tick "drives the UI" to also check on screen). Command:
  `wd check rl_zocdoc@tasks [--ui]`.
- What happens: each process fires one real event, the change is read back through the app's own GET endpoints
  (and, with `--ui`, seen changing on a page through the live proxy with no reload), then undone. Failing processes
  are switched off.
- Saved: `clones/<clone>/readiness.md` / `.json`; with `--ui`, before/after screenshots in `runs/check-ui-*`.
  Zocdoc: 5/5 processes pass.

## Stage 2: run and grade (phases 1 and 2)

### 4. Run a task
- Dashboard: **Tasks** → pick tasks → **Run once in the dynamic world**. Choose who does it (API agent, oracle, by
  hand), **where it runs** (Mac copy or Docker copy), world on/off, aim, busy, seed, time policy, controls.
- What happens, in order:
  1. grade the start state (the nop control; a task that already passes measures nothing);
  2. start the world (fully dynamic, aimed at the task's rows if asked);
  3. the doer works. With time policy `step`, each API call moves the world's clock 10 s, for example:
     the agent lists Dr. Yazd's slots (9:00, 10:00, 11:00) → the world lets another patient take 9:00 → the agent's
     booking of 9:00 fails → it re-reads and books 10:00;
  4. grade the end state; record every agent and world change;
  5. optional: the same doer again with the world off (static baseline), and the world alone (world-only control);
  6. a verdict (`passed`, `passed-despite-world`, `failed-because-of-world`, `failed-even-without-world`,
     `world-alone-passes`, ...) and, with an LLM key, an explanation;
  7. undo everything, so the next run starts from the same state.
- Saved: `runs/tasks/<run id>/` (`run.json`, `reward.json`, `changes-*.jsonl`, `llm.jsonl`) and the world's own
  record in `runs/<clone>-task-<task>-s<seed>-<time>/`.

### 5. Fair grade and controls
Part of every run (step 4) when the world is on:
- **Neutral grade**: the world's changes are undone in the sandbox, then the task's grader runs again, so only the
  agent's own work counts. If the agent booked 10:00 and the world later cancelled it, the agent still gets credit.
- **Void** when the world used up every option (every slot taken); **met_world** when the world touched the
  task's rows before the agent acted; **no_collateral** when the agent changed nothing it should not have.
- Shown on the run page (Fair grade card, reward breakdown, controls) and in `reward.json`.

### 6. Evaluate
- Dashboard: **Evaluations** → New. Pick tasks, k, aims, busy, base seed, where it runs, time policy.
- What happens: tasks × aims × k runs, trial i uses seed `base + i` for every task, controls in trial 1. Statistics:
  pass@1 ± SE, pass@k, pass^k, static vs dynamic effect, fair pass@1, voids, difficulty bands, LLM cost. Runs with
  no result (e.g. the LLM key stopped answering) can be rerun with the same seeds.
- Saved: `runs/evals/<id>/eval.json` (+ its task runs). Zocdoc's 24 tasks × k=5: pass@1 76.7% ± 8.5, pass^5 75.0%,
  24/24 tasks valid.

## Stage 3: make trustworthy tasks (phases 3 and 4)

### 7. Oracle and gate
- Dashboard: **Oracles** → write / repair / validate (one task or all). Command:
  `wd oracle write|validate rl_zocdoc@tasks <task>|--all`.
- What happens: the LLM drafts `solve(api)` from the task, its grader, the API catalog, the world's processes near
  the task and the shortest passing agent run. It runs in its own process and reaches the app only through the
  driver, so each call is a recorded step. The **gate**: world off 1.0; world on a fair pass at aims light and heavy
  × 2 seeds (time policy step); nop and world-only below 1. Up to 3 repair rounds from the evidence.
- Saved: `oracles/<clone>/<task>/oracle.py` and `oracle.json` (status, gate results, model, hashes).
  Zocdoc 24/24 validated; Signal 18/18.

### 8. Variants
- Dashboard: **Variants** → make (reactive or noise). Command:
  `wd variant make <clone> <task>|--all --kind reactive|noise [--tool-failures 0.1] [--busy N]`.
- Reactive: the LLM (`variant_model`, gpt-4.1) gets the base task, its grader, its FEATURES.md section, the app's
  endpoints, the base oracle's calls and a *menu* of concrete events the world can make near the task, and writes
  a new instruction and grader whose answer depends on the event (e.g. the emoji comes from Emily's message that
  arrives right after the agent's 2nd call). Then it gets its own oracle and gate, plus the **static oracle check**:
  the base oracle's calls replayed blindly must fail, or the variant is dropped as "not reactive".
- Noise: the base task and grader unchanged; 10% of the doer's calls fail with 503 (seeded) and the world is busier.
- Saved: `variants/<clone>/staging/<id>/` (`task.json`, `grader.py`, `auxiliary_data.json`, `variant.json`).

### 9. Review
- Dashboard: **Review** (board, and one page per task with the five stages and the decision form). Commands:
  `wd review board <clone>`, `wd review audit-llm <clone>`, `wd review decide <clone> <task> approve|changes|reject --by <name>`.
- Stages: author → gate passed → independent solver (an agent or person who never saw the answer passed it,
  fairly) → LLM audit (advice: unfair or gameable graders) → a person's decision. Only a person can approve; a later
  change to any file shows `changes-since-approval`.
- Saved: `reviews/<clone>/<task>.json`.

## Stage 4: ship and use

### 10. Dataset version
- Dashboard: **Datasets** → create, items, build. Commands: `wd dataset create|add|build <name>`.
- What happens: chosen items (by minimum review status) are frozen into a semver version with a hash of every file;
  removed/changed items bump the major, added the minor, anything else the patch. A canary GUID is stamped in every
  exported file but `instruction.md`. Dev seeds are public; held-out seeds are secret, and only their commitment
  `sha256(salt + seeds)` is in the manifest.
- Saved: `datasets/<name>/dataset.json`, `datasets/<name>/versions/<v>/manifest.json`; the secret seeds in
  `state/datasets/<name>/heldout.json` (gitignored, mode 600).

### 11. Harbor export and check
- Dashboard: **Harbor export** (per clone) or **Datasets** → a version → export / run. Commands:
  `wd harbor build|export|run <clone>`, `wd dataset export <name>@<v> --split dev|heldout --lint`, `wd dataset check`.
- What happens: each item becomes a Harbor task folder whose environment is three containers: `app` (the clone's
  API), `world` (the World Driver sidecar, the agent's only way to the app) and `main` (the agent). Harbor builds
  them fresh, runs the agent, grades it, and deletes them. The check: the oracle must score 1.0 on every task and
  nop 0.0 on every task.
- Saved: `exports/harbor/<clone>/`, `exports/datasets/<name>@<v>/<split>/`, results in `runs/harbor/<job>/`.
  `dynamic-zocdoc-signal@1.0.0` dev split: `harbor lint` 61/61, oracle 61/61 = 1.0, nop 61/61 = 0.0.

### 12. Phase 5 (not built yet)
Run thousands of these in parallel in the cloud (images pushed to a registry, remote sandboxes) and use the rewards
to train agents with reinforcement learning, not only to test them.

## Watching it happen
- **Live app**: Clones → the clone → **Open live app** (Mac copy) or Docker → **Open live app** (Docker copy).
  Pages opened through a live proxy update in place when the world or a run changes the data.
- **Live world**: Clones → the clone → Start a live world (Mac) or **Start world in Docker**; the Live world panel
  lists events coming up and fired.
- **Run pages**: Task runs → a run: grades before and after, every change by agent and world, the fair grade, the
  timeline, the explanation.
- **Docker Desktop**: the Docker copy's containers stay up (`sw-<clone>-app-1`, `-proxy-1`, `-world-1`); Harbor's
  containers appear for about 40 s per task while a Harbor job runs.
