# Where everything is saved

All paths are relative to this repo. "Local only" folders are gitignored: they stay on the machine that made them.

## In git

| Path | What it holds |
|---|---|
| `clones.yaml` | The registry: one entry per clone (url, repo path, pack, auth, optional `sandbox_ref` task branch). |
| `llm.yaml` | Optional LLM: provider, `model` (gpt-4.1-mini), `variant_model` (gpt-4.1), optional `oracle_model`, and `key_env`, the *name* of the key's env var. Never the key. |
| `packs/<category>.yaml` | Realistic numbers per kind of app: 24-hour activity, rates, delays, text templates. |
| `schema/world.schema.json` | Validates `world.yaml`. |
| `clones/<clone>/world.yaml` | The learned world: agent user, clock, people, processes. `generated:` is rewritten by `wd init`; `overrides:` is yours and always kept. |
| `clones/<clone>/templates.json` | How the app itself writes rows (learned write templates), and endpoints that could not be learned, with why. |
| `clones/<clone>/protected.json` | Rows the grader tasks depend on (used when protection is on, and for impact reports). |
| `clones/<clone>/fingerprint.json` | Hashes of the clone's OpenAPI and table list at init (drift detection). |
| `clones/<clone>/readiness.md` / `.json` | The readiness check (the proof of each passing process). `demo.yaml`: optional on-screen demo steps. |
| `clones/<clone>/web_reads.json` | Reads the website itself made through the live proxy that are not plain GETs (GraphQL queries, POST reads), at most 3 per operation; the check replays them. |
| `clones/<clone>/web_writes.json` | Example writes the website made through the live proxy (method, path, JSON body; passwords, tokens and card numbers blanked), at most 2 per endpoint; oracle drafting copies their shape and values. Neither file goes into the world image. |
| `oracles/<clone>/<task>/oracle.py` | The answer key: `solve(api) -> str`. |
| `oracles/<clone>/<task>/oracle.json` | Its status (`validated` / `failed`), gate results (static, nop, world-only, world-on runs), model, rounds, hashes. |
| `variants/<clone>/staging/<id>/` | A variant task: `task.json`, `grader.py`, `auxiliary_data.json` (the clones' format) and `variant.json` (kind, base task, events, noise). |
| `reviews/<clone>/<task>.json` | The review record: LLM audits, a person's decisions, the hashes each decision covered. |
| `datasets/<name>/dataset.json` | A dataset: canary GUID, dev seeds, items, minimum review status. |
| `datasets/<name>/versions/<v>/manifest.json` | One immutable version: every item with file hashes, review stage, band, events, seed; worlds, images; the held-out commitment. |
| `driver/world_driver/` | The code (see the README's code map). |
| `tests/` | `pytest` suite; `tests/fakeclone.py` is a tiny SQLite clone for fast tests. |
| `scripts/` | `sandbox.sh` (run a clone copy), `ui_demo.py` (on-screen demo), replay and fairness checks, generality pass. |
| `patches/` | Fixes for clone bugs found along the way (Signal's instrumentation edge case, Slack's reaction keys), for the clone owners; nothing here applies them to `../dynamic-rl`. |
| `docs/` | These docs, the original brief (`TASK.md`), research (`research/INDUSTRY_STANDARD_TASKS.md`), the design diagram. |
| `industry_standard_tasks/` | Example task packages studied for the research (their recorded `runs/` stay local). |
| `PROGRESS.md`, `REPORT.md`, `SURVEY.md` | Milestone log, the 10-clone generality report, the first survey. |

## Local only (gitignored)

| Path | What it holds |
|---|---|
| `.env` | The LLM key (`OPENAI_API_KEY=...`). Read into the environment only; never printed or copied. |
| `.venv/`, `.venv-harbor/` | The driver's venv; Harbor's own venv (Harbor pins other library versions). |
| `.sandboxes/<clone>/` | Disposable running copies of clones (`git clone --local`), with their logs `.backend.log` / `.frontend.log`. |
| `.baselines/` | Read-only snapshots of every repo in `../dynamic-rl` to prove nothing there changed (`wd baseline verify`). |
| `tasks/<repo>/branches/<branch>/grader/` | Mirror of each `atomic-feature-tasks` branch's tasks and graders (read with `git show`). |
| `tasks/<repo>/generated/` | Tasks generated from an uploaded FEATURES.md. |
| `uploads/<repo>/` | Uploaded FEATURES.md files. |
| `runs/tasks/<run id>/` | One task run: `run.json` (everything: settings, steps, grades, verdict), **`reward.json`** (flat rewards, see [CONCEPTS.md](CONCEPTS.md#rewardjson-field-by-field)), `changes-dynamic.jsonl` / `changes-static.jsonl` (every change, labelled agent or world), `llm.jsonl` (the agent's LLM calls). The run's page in the dashboard shows each change-log row (who, old → new, the world event behind it, undone or kept by the neutral grade), how the verdict was decided, and opens every file here. |
| `runs/<clone>-task-<task>-s<seed>-<time>/` | The world's own record of that run: `schedule.jsonl` (planned), `events.jsonl` (done), `impact.json`, `checksums.json`, `meta.json`, `status.json`. |
| `runs/<clone>-live-s<seed>-*`, `runs/<clone>-episode-s<seed>-*` | Live worlds and episodes (`wd run`); `status.json` is rewritten every second while one runs. |
| `runs/evals/<id>/eval.json` | An evaluation: settings, its runs, statistics. |
| `runs/harbor/<job>/<trial>/` | A Harbor trial: `result.json`, `trial.log`, `agent/`, `verifier/reward.json`, `verifier/grading.json` (raw and neutral grades per criterion, the undo, the verdict), and `artifacts/evidence/` from the world sidecar: `final_state.json`, `neutral_state.json`, `report.json` (events, the agent's calls, changes by table), `fair.json`, `neutral.json` (with the undone and kept change ids) and `changes.jsonl` (every change-log row; trials on world images built from 2026-12-04). The dashboard shows all of it on the trial's page (Harbor export → a trial → Open). |
| `runs/check-ui-*`, `runs/demo-*` | Before/after screenshots from `wd check --ui` and `scripts/ui_demo.py` (headless Chromium on this machine). |
| `exports/harbor/<clone>/` | Exported Harbor task folders. `exports/harbor/_build/` holds image build contexts. |
| `exports/datasets/<name>@<v>/<dev\|heldout>/` | A dataset version exported for Harbor. |
| `exports/docker/<clone>/` | The Docker copy's generated `compose.yaml`, `clones.yaml`, `llm.yaml`. |
| `state/procs.json`, `state/logs/` | Processes the dashboard started, and their logs. |
| `state/locks/<clone>.lock` | One writer per clone at a time (runs, jobs, scripts). |
| `state/datasets/<name>/heldout.json` | The secret held-out seeds (mode 600). |

## Finding things quickly

```bash
ls -t runs/tasks/*/reward.json | head                       # newest task-run rewards
find runs/harbor -name reward.json | head                   # Harbor trial rewards
cat oracles/rl_zocdoc@tasks/<task>/oracle.json              # one oracle's gate
open -R runs/tasks/<run id>/reward.json                     # show it in Finder (macOS)
```
