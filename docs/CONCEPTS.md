# Concepts, in plain words

Every idea the World Driver uses, explained with one running example: the Zocdoc clone and the task
**"Book an appointment draft with Dr. Arash Nassim Yazd for his first available slot."**

## The starting point

| Word | Meaning | Example |
|---|---|---|
| **Clone** | A copy of a real web app (website + API + database), one repo per app in `../dynamic-rl/`. | `rl_zocdoc` (book doctors), `rl_signal` (chat), `rl_slack`. |
| **Task** | A job for an AI agent, written in words, plus where it starts. Tasks live on a clone's `atomic-feature-tasks/*` branch (`grader/staging/<id>/task.json`). | "Book Dr. Yazd's first available slot." |
| **Grader** | A small program (`grader.py`) that reads the app's database after the attempt and gives a reward: 1.0 pass, 0.0 fail. It may check several *criteria*. | "Is there a booking draft for provider 3523?" |
| **Agent** | Whatever attempts the task. Here: an LLM using the app's own API (`agent.py`), the oracle, nobody (nop) or a person in the browser. | gpt-4.1-mini calling `GET /api/directory/providers/...`. |

## The problem and the fix

Clones are **frozen**: nothing changes unless the agent acts. Real apps are not: while you book a doctor, another
patient can take your slot; while you reply to a friend, a new message arrives. An agent trained only on frozen apps
breaks in the real world.

| Word | Meaning | Example |
|---|---|---|
| **World Driver** (`wd`) | This repo. A program beside a clone that plays *the rest of the world*: other people and the passage of time. It changes the clone's data while the agent works, without any change to the clone's code. | It lets "patient-33" book slot 13936 while the agent is still reading the calendar. |
| **World** | The simulated people and time for one clone, learned from the clone's own data by `wd init` and saved in `clones/<clone>/world.yaml`. | Zocdoc's world: other patients, offices, ratings. |
| **Process** | One kind of thing the world does. Eight generic kinds: `arrival` (new rows), `take` (someone uses up a resource), `advance` (a status moves on), `drift` (a number changes), `expire`, `cancel`, `cascade` (a change spreads, e.g. a notification), `talk` (an LLM reply). | `take:appointment_slots.is_booked`, `arrival:provider_reviews`, `cancel:appointments.status`. |
| **Event** | One firing of a process: one concrete change. | patient-33 takes slot 13936 at 00:01:31 virtual time. |
| **Seed** | A number that fixes all the world's randomness. Same seed, same world, every time, like a game replay. | Seed 1000 always takes the same slots at the same moments. |
| **Busy** | Multiplies every process's rate. 1 is realistic; task runs default to 6 so something happens within a short task. | busy ×6: six times as many bookings per minute. |
| **Aim** | How much the world focuses on the task's own rows: `none`, `light` (a few events on them early), `heavy`, `all` (until nothing is left). | aim `light`: another patient takes one of Dr. Yazd's slots early. |
| **Label** | Every change the world makes is stamped `world:<actor>` in the clone's change log (`dbchangelog`), so it can be told apart from the agent's changes and undone. | `world:patient-33`. |
| **Undo** | Every write can be reversed from the change log (delete inserts, restore updates, re-insert deletes). Runs always end by undoing everything, so the next run starts from the same state. | After a run, slot 13936 is free again. |
| **Live proxy** | A small server in front of a clone's website. Pages opened through it refresh the parts that changed, with no reload, when the world changes the data. | The availability tile goes 5 → 3 appointments while you watch. |
| **Sandbox** | A disposable running copy of a clone under `.sandboxes/<clone>/`, so the repo in `dynamic-rl` is never touched. `<repo>@tasks` copies use the task branch's data. | `rl_zocdoc@tasks` on `localhost:3111`. |
| **Docker copy** | A second copy of a clone as containers (website + API, live proxy, live world), beside the Mac copy, on its own address. See [DOCKER.md](DOCKER.md). | `rl_zocdoc@tasks` in Docker on `localhost:4111`. |

## Phase 1: can one result be trusted?

| Word | Meaning | Example |
|---|---|---|
| **Task run** | One attempt: grade the start, start the world, let the doer work, grade the end, undo everything. Saved in `runs/tasks/<run id>/`. | `runs/tasks/20261202-222936-rl_zocdoc@tasks-f955985c-3/`. |
| **Nop** ("no operation") | A doer that does nothing. The grader must say **fail**; if doing nothing passes, the task is broken. Every run grades the start state, which is the nop control. | The appointment is already cancelled in the start data → nop passes → task broken. |
| **World-only control** | The world runs alone, nobody does the task. Must also **fail**; if the world alone can pass it, the task measures luck, not the agent. | The world happens to make the booking the task asks for. |
| **Static baseline** | The same agent on the same task with the world **off**, to see what the moving world costs. | Passes with the world off, fails with it on → "failed because of world". |
| **Evaluation** | Many runs: tasks × aims × k trials, with seeds `base + i`. Reports pass@1 ± standard error, pass@k, pass^k, difficulty bands. Saved in `runs/evals/<id>/eval.json`. | Zocdoc 24 tasks × k=5: pass@1 76.7% ± 8.5. |
| **pass@k / pass^k** | pass@k: at least one of k tries passes. pass^k: all k pass (reliability). | pass@5 83.3%, pass^5 75.0%. |
| **Band** | easy / medium / hard / unsolved, from an evaluation's pass rate. "hard (oracle only)": no agent solved it but the oracle did. | 18 easy, 2 hard, 4 unsolved. |

## Phase 2: fair grading in a moving world

| Word | Meaning | Example |
|---|---|---|
| **Neutral grade** | Undo the world's changes (in the sandbox), then grade: only the agent's own work counts. | The agent booked 10:00, then the world cancelled it: the neutral grade still passes. |
| **Fair reward** | The neutral grade, or the raw grade when the world changed nothing. | 1.0. |
| **Void** | The world used up every option the task needed (e.g. took every slot), so the run says nothing about the agent. Not counted as a fail. | aim `all`: no slot left → void. |
| **met_world** | The world changed the task's rows *before* the agent's first write: the agent had to adapt. | 1 → the agent met a changed calendar. |
| **No collateral** | The agent changed nothing outside the tables the task expects. | 1. |
| **Time policy** | How the world's clock moves: `wall` (real time), `paused` (waits while the model thinks), `step` (each agent call moves it a fixed 10 s, so same seed + same actions = identical world log). | `step`: replayable runs. |

## Phase 3: answer keys and Harbor

| Word | Meaning | Example |
|---|---|---|
| **Oracle** | The answer key: a small Python program, `solve(api)`, that does the task perfectly through the app's API **and reacts** to what the world changed (it re-reads availability instead of replaying "book 9:00"). Saved in `oracles/<clone>/<task>/oracle.py` + `oracle.json`. | Walks Dr. Yazd's availability week by week and books the first free slot. |
| **Gate** | The test an oracle must pass before a task is trusted: world off → 1.0; world on at aims light and heavy × 2 seeds → a fair pass; nop and world-only → below 1. Then status `validated`. | All 24 Zocdoc tasks validated (4/4 world-on each). |
| **Why oracles matter** | If an agent fails, is the agent bad or the task broken? A validated oracle proves the task can be solved, and the nop proves it can be failed. | The 4 tasks no agent solved: the oracle solved them → agent errors. |
| **Harbor** | The industry's standard harness for agent benchmarks (Terminal-Bench team). A task is a folder (`instruction.md`, `environment/`, `tests/`, `solution/`); `harbor run -a <agent>` builds fresh containers per task, runs the agent, grades it, deletes the containers. | `harbor run -a oracle` → 24/24 reward 1.0; `-a nop` → 24/24 reward 0.0. |
| **World sidecar** | In a Harbor task, a container running the World Driver between the agent and the app, so the world keeps moving inside Harbor too. | The agent's `APP_URL` is `http://world:8080`. |

## Phase 4: new dynamic tasks and a dataset

| Word | Meaning | Example |
|---|---|---|
| **Variant** | A new task made from a validated one. Saved in `variants/<clone>/staging/<id>/`. | |
| **Reactive variant** | Something specific happens mid-task (a **task event**, fired right after the agent's n-th call), and the correct answer depends on it. | "Emily will message you which emoji to use; react to Naomi's message with it." |
| **Noise variant** | Same task, same grader, but ~10% of the agent's calls fail with 503 on purpose and the world is busier. A careful agent retries. | 4 of 52 calls failed; the agent retried and passed. |
| **Static oracle check** | The old solution's calls, recorded with the world off, replayed blindly on the variant. It must **fail**; if it still passes, the event did not matter and the variant is dropped. | 20 Signal drafts dropped as "not reactive". |
| **Review** | The publishing pipeline: author → gate → independent solver → LLM audit (advice) → a person's decision (approve / changes / reject). Only a person can approve. Saved in `reviews/<clone>/<task>.json`. | 57 ok, 4 concerns from the LLM audit. |
| **Dataset version** | A frozen, numbered collection of reviewed tasks (`datasets/<name>/versions/<v>/manifest.json`), with a hash of every file, immutable once built. | `dynamic-zocdoc-signal@1.0.0`: 61 items. |
| **Canary** | A unique code stamped in every exported file (except `instruction.md`). If a model can repeat it, the dataset leaked into its training data. | |
| **Dev / held-out seeds** | Dev seeds (1000–1004) are public. Held-out seeds are secret worlds kept back (in gitignored `state/datasets/`); the manifest stores only a commitment `sha256(salt + seeds)`. | Nobody can tune an agent to the exact worlds of the hidden test. |

## reward.json, field by field

Every task run writes `runs/tasks/<run id>/reward.json` (flat numbers, Harbor's format; `null` = not measured):

| Field | Meaning |
|---|---|
| `reward` | The grader's reward on the main attempt (world on, or the only attempt). |
| `success` | 1 when `reward` is 1.0. |
| `criteria` | Share of the grader's criteria that passed. |
| `goal_static` | The grader's reward when the same doer ran with the world off (static baseline). |
| `adapted` | 1 when it passed with the world on and off; 0 when only the static run passed (the world beat it). |
| `nop` | Control: the grader on the untouched start state; must be 0. |
| `world_only` | Control: the grader after the world ran alone; must be 0. |
| `controls_ok` | 1 when every control that ran stayed below 1. |
| `gated_reward` | `reward`, counted only when `controls_ok`, else 0. |
| `neutral` | The grader on the end state with the world's changes undone (the agent's own work). |
| `fair_reward` | `neutral` (or `reward` when nothing was undone); `null` when the run is void. |
| `void` | 1 when the world used up every option the task needed. |
| `no_collateral` | 1 when the agent changed nothing outside the expected tables. |
| `met_world` | 1 when the world changed the task's rows before the agent's first write. |
| `adapted_to_change` | Fair pass/fail when `met_world`; `null` otherwise. |
| `event_fired` | Variants: 1 when every task event fired. |
| `adapted_to_event` | Variants: the fair (else raw) pass when the events fired. |
| `tool_failures` | Noise variants: how many of the doer's calls failed on purpose. |

Harbor writes its own copy per trial in `runs/harbor/<job>/<trial>/verifier/reward.json`, with `reward`, `raw`,
`success`, `criteria`, `void`, `met_world`, `no_collateral`, `world_changes` and `agent_calls`.
