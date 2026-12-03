# Docker: the Docker copy and Harbor

Docker is used in two different ways. Neither changes the clone repos in `../dynamic-rl/`.

| | **Docker copy** (`dockerview.py`) | **Harbor tasks** (`harbor.py`, `world_serve.py`) |
|---|---|---|
| Purpose | Run and *see* a clone in containers, beside the Mac copy | Package tasks so anyone can run their agent on them |
| Containers | `app` (website + API), `proxy`, `world` | `app` (API only), `world` (sidecar), `main` (the agent) |
| Lifetime | Stay up until you press Stop | Created per task, deleted when the task ends (~40 s) |
| Reachable from the Mac | Yes: `127.0.0.1` ports | No: a private network, no published ports |
| Started from | Clones → a clone → Docker | Harbor export page, Datasets → version → run, `wd harbor run` |

## The Docker copy

A second copy of a clone as long-lived containers, in the compose project `sw-<clone>`. The Mac copy keeps running,
untouched, on its own address.

| Container | What it is | Address (Zocdoc tasks copy) |
|---|---|---|
| `sw-rl-zocdoc-tasks-app-1` | The clone's own production image, built with **its own `Dockerfile`** (nginx in front of the Next.js website and the FastAPI API), from the sandbox copy's committed code (`git archive`) and the data its tasks were written for (`git show <task branch>:backend/data/data.db`). | `http://localhost:4111` (website and `/api`) |
| `sw-rl-zocdoc-tasks-proxy-1` | The live-update proxy (`wd proxy`) from the world image. Open the app through it and pages update in place. | `http://localhost:9200` |
| `sw-rl-zocdoc-tasks-world-1` | A live world (`wd run --mode live --no-llm-text`), off until started. Its log is one line per event; its run records go to this repo's `runs/` (mounted), so the dashboard's live-world panel shows it. | – |

Ports: the app gets `4000 +` the Mac port's last three digits (3111 → 4111, 8121 → 4121), proxies 9200–9299. All
are bound to `127.0.0.1` only. The generated compose file is `exports/docker/<clone>/compose.yaml`.

### Using it (dashboard)
1. **Clones → the clone → Docker → Start in Docker.** The first start builds two images (the app image is about
   5 GB and takes several minutes; the world image is small); later starts reuse them. Follow the job log.
2. **Open live app** opens the Docker copy through its proxy. **Log** on each container shows `docker logs`.
3. **Start world in Docker** (with a busy factor) starts the live world container; **Stop world** removes it.
4. To run a task or an evaluation on the Docker copy, choose **Where it runs: Docker copy** in the run or
   evaluation form. The agent, oracle, world and grader then reach only the Docker copy's address
   (`registry.client_of(entry)` with the entry from `dockerview.docker_entry`). Runs show a **Docker** chip.
5. **Stop Docker** removes the containers, their network and the app's data volume: the next start is fresh.

Rules:
- A task run brings its own world, so a Docker run refuses to start while the Docker live world runs (stop it).
  The Mac copy and the Docker copy are separate apps with separate data; a live world on one never touches the other.
- No LLM runs inside the containers and no secret is passed in: people's text comes from data and templates.
- Oracle validation (the Oracles page) runs on the Mac copy.

### Checked on rl_zocdoc@tasks (2026-12-03)
- An oracle run on the Docker copy (world on, aim light, step time): verdict `passed-despite-world`, 10 world
  changes and 1 agent change, `met_world` 1, `fair_reward` 1.0.
- During a second Docker run the Mac copy received 0 requests (its log did not grow) while the Docker app logged
  678 lines.
- The world container's first event (patient-33 took slot 13936) is in the Docker copy only.

### By API
`GET /api/clones/{name}/docker`, `POST /api/clones/{name}/docker/{up|down|world-up|world-down}`,
`GET /api/clones/{name}/docker/logs/{app|proxy|world}`, and `runs_on: "mac" | "docker"` on `POST /api/runs` and
`POST /api/evals` (see `driver/world_driver/dashboard/API.md`).

## Harbor tasks

[Harbor](https://harborframework.com) (0.27.0, installed only in `.venv-harbor`) is the standard harness for agent
benchmarks: a task is a folder, and `harbor run -p <folder> -a <agent>` runs it.

What one Harbor trial does, for the Dr. Yazd booking task:
1. **Builds the room**: three fresh containers from `environment/docker-compose.yaml`:
   - `app`: the clone's backend (`scaler-worlds/app-<clone>`, built by `wd harbor build` the way the clone's own
     Dockerfile builds its backend stage, with the task branch's data; no website, the agent works through the API);
   - `world`: the World Driver sidecar (`scaler-worlds/world-<clone>`, `wd world-serve`), the agent's only way to the
     app (`APP_URL=http://world:8080`); it runs the seeded world and moves its clock 10 s per agent call;
   - `main`: where Harbor installs and runs the agent (or the oracle, or nop).
2. **Seats the agent** with `instruction.md`.
3. **The attempt**: every call goes through the world, which forwards it to the app and lets the world act.
4. **Pens down**: Harbor stops `main`; `wd world-collect` writes the world's evidence; the verifier
   (`tests/grade.py`) grades raw and neutral with the task's own grader and applies the fair verdict.
5. **Marks**: `runs/harbor/<job>/<trial>/verifier/reward.json`.
6. **Clears the room**: all three containers are deleted (`"delete": true`), so `docker ps` shows nothing afterwards;
   the images stay.

Checks run: Zocdoc tasks oracle 24/24 = 1.0 and nop 24/24 = 0.0; `dynamic-zocdoc-signal@1.0.0` dev split: lint
61/61, oracle 61/61 = 1.0, nop 61/61 = 0.0.

## Images on this machine

| Image | Built by | Size |
|---|---|---|
| `scaler-worlds/site-<clone>:<commit>-<data blob>` | Docker copy (the clone's own Dockerfile) | ~5 GB (website, API, map tiles) |
| `scaler-worlds/app-<clone>:<hash>` | `wd harbor build` (backend only) | ~1 GB |
| `scaler-worlds/world-<clone>:<hash>` | both (this driver, `python:3.12-slim`) | ~244 MB |

Tags carry a hash of their inputs, so an unchanged clone or driver reuses its image.
