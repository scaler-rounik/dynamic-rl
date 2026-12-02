# Industry-standard agent tasks, Harbor, and what it means for dynamic worlds

Research, 2026-12-02. Two sources:
- **A. The local folder:** `industry_standard_tasks/` (6 tasks, 3 formats), read without changes. Both Harbor graders were run against their reference answer and against an empty output.
- **B. Web research:** Harbor's docs and source, and the design papers for Terminal-Bench 2.0, SWE-bench Verified, τ/τ²-bench, WebArena/VWA, OSWorld, AppWorld, WorkArena, TheAgentCompany, GDPval, BrowseComp(-Plus), MCP-Universe, MCP-Bench, Toolathlon, Gaia2/ARE, Vending-Bench and SWE-bench-Live, plus the Agentic Benchmark Checklist (ABC) and Anthropic's eval guidance. Links are in section 6.

---

## 1. What the local examples are

| | gdpx-harbor (2) | ui-cu (3: browser-use / screen-only) | mcp-stg tax-practitioner-27 |
|---|---|---|---|
| Format | Harbor task dir | Harbor `bundle/`, plus an xAI RL conversion `xai_task/` | Shared world + MCP tool gym ("Symphony") |
| World | Static files baked into the image | Pinned multi-app image (Epic, Outlook, Teams, PACS, QuickBooks…) + its DB | Hash-pinned SQLite seeds, restored into a fresh root per episode |
| Agent interface | Shell | browser-use MCP, or pixel MCP in a kiosk | 404 app MCP tools + a filesystem |
| Grader | `check.py` vs `expected.json` → `/logs/verifier/reward.txt` | `grade.py`: SQL/Python `check`s on the final `/api/state`, plus a Codex judge on the state diff → `reward.json` | Rubric judge with evidence tools (`query_database(version=initial/final)`) → weighted binary |
| Proof the task works | `solve.sh` → **1.0**, empty → **0.0** (we verified this) | Every `check` must be false on the initial snapshot; 8 recorded rollouts | 330 recorded runs (no reference solution) |
| Time | In the story only | App clock frozen | `RL_ENV_CURRENT_DATE` frozen |
| Other actors / dynamics | None | None | None (`task_shape: single_turn`, `simulated_user: false`) |

Notes:
- **mcp-stg uses the same generator as our clones.** Its apps are built from the same `scaler_rl_env_generator` (`dbchangelog`, `datetime_override.py`, `RL_ENV_CURRENT_DATE`). Its world contract (seed → per-episode state root → `populate` / `snapshot` hooks → initial and final DB) is very close to what our sandboxes do. The World Driver could plug in there.
- **Every grader assumes the agent made every change.** The ui-cu judge prompt builds a CREATED / CHANGED / DELETED diff and attributes all of it to the agent, with a "no collateral changes" criterion and a null-work guard. A moving world breaks that unless system changes are labelled. **Our change log already labels them (`world:*` vs agent).** That is our main advantage.
- **Flaws in the examples, worth avoiding:**
  - The Harbor judge rubric is declared but never wired into `test.sh`.
  - The xAI conversion drops every deterministic `check`.
  - The newer `grade.py` scores ABSTAIN as a pass by default.
  - One app image is `:latest`, not pinned.
  - The screen-only runs mostly timed out.

---

## 2. Harbor in one page

- **What it is:** by the Terminal-Bench team, and the official harness for Terminal-Bench 2.0. Apache-2.0, installed with `uv tool install harbor`.
- **Core concepts:**
  - **task:** instructions plus a sandbox plus a verifier
  - **dataset:** a set of tasks
  - **agent:** a program that completes tasks
  - **trial:** one attempt at one task
  - **job:** many trials run in parallel
- **Task directory:** `instruction.md`, `task.toml` (schema 1.4), `environment/` (a Dockerfile, or a `docker-compose.yaml` where the agent runs in `main` and sidecars are gated on `service_healthy`), `solution/solve.sh`, `tests/test.sh`.
- **`task.toml` covers:**
  - timeouts for the agent, verifier and build
  - resources: CPUs, memory, GPUs
  - `network_mode`: `no-network`, `public`, or `allowlist` with hosts
  - `[[environment.mcp_servers]]` and a healthcheck
  - `artifacts` snapshotted before verification
  - free-form `[metadata]`
  - verifier `environment_mode = separate`: a fresh sandbox that receives only the artifacts, so the task can be regraded later
- **Reward:**
  - `test.sh` writes `/logs/verifier/reward.txt` (a number) or `reward.json` (labelled metrics).
  - **RewardKit** combines Python checks, TOML-defined LLM judges (binary or likert) and agent judges. Aggregation: weighted-mean, all-pass, threshold or `required-pass`.
  - Metrics are a mean per key. pass@k has to be computed from repeated samples.
- **Agents:** about 45 built in (claude-code, codex, openhands, gemini-cli, cursor-cli, terminus…), plus custom ones (`BaseInstalledAgent`, or `BaseAgent` driving `environment.exec`).
  - **`oracle`** runs `solve.sh`; a task must score 1.
  - **`nop`** does nothing; a task must score 0.
- **Sandboxes:** docker (default), podman, daytona, modal, e2b, runloop, gke, ec2, … Support for Compose, GPUs and network policy varies.
- **Multi-step tasks:** step gates with `min_reward`, and a reward strategy of `mean` or `final`. **Simulated user:** `--user-agent` / `--user-model` / persona, connected over ACP. Determinism is not addressed.
- **RL:** an official SkyRL integration, the Tinker "Harbor RL" recipe, and hosted rollout APIs.
- **Adapters:** convert a benchmark into Harbor tasks. The oracle must score 100%. Parity runs on the original and the Harbor version report mean ± SEM.
- **Anti-reward-hacking:**
  - a separate verifier by default
  - `harbor lint` (test leaks into the image, unpinned dependencies, privileged containers, writable bind mounts)
  - `harbor check` (an LLM reviews the task) and `harbor analyze` (flags suspected reward hacking)
  - a non-root agent, deleting stale reward files, network allowlists
- **What Harbor has nothing on:** virtual time, scheduled events or other actors during a trial. A dynamic world has to live **inside the task environment**, as a sidecar, with its event log exported as an artifact.

---

## 3. How industry tasks are made: the common pipeline

1. **Author.** A domain expert writes the task, the environment and the setup.
   - Real requests in a persona's voice (GDPval: experts with 14 years' experience on average; ui-cu and gdpx: terse "assigned to an associate" prompts).
   - Self-hosted apps, never live sites (WebArena, Toolathlon, AppWorld). Live sources broke OSWorld (13 of 46 Chrome tasks) and Terminal-Bench 1.0 (a YouTube task).
2. **Specify a unique outcome.**
   - τ-bench refines each instruction over 40+ trials "until no ambiguity remains", so exactly one end database is valid.
   - Terminal-Bench requires that tests pass if and only if the end state is acceptable.
   - Unachievable variants exist on purpose: WebArena's "N/A" tasks, OSWorld's infeasible tasks (8%).
3. **Grade the outcome, not the path.**
   - State checks: database queries, site APIs, locators (WebArena r_prog, OSWorld's 134 evaluators, WorkArena).
   - A database diff with expected changes (C_expect), allowed changes (C_allow) and **no other changes** (AppWorld's collateral-damage check).
   - Rubric judges only for free text, validated against humans. GDPval's automated grader agrees with experts 66% of the time, against 71% between experts. MCP-Bench shuffles the rubric order 5 times.
4. **Prove it can be solved and can't be faked.**
   - an oracle or reference solution scoring 1 (Harbor, AppWorld, WorkArena's "cheat" functions, TheAgentCompany's screenshot proof)
   - a nop agent scoring 0; on τ-bench airline, a do-nothing agent scores 38% (ABC R.13)
   - checks shown to fail on the initial state (ui-cu)
   - an adversarial exploit agent (Terminal-Bench 2.0)
5. **Review.**
   - Terminal-Bench 2.0 kept 89 of 229 submitted tasks, at about 3 reviewer-hours per task, with 2 extra auditors.
   - SWE-bench Verified used 3 annotators per sample, took the worst severity, and dropped 68%.
   - Gaia2: annotator A writes a scenario, B and C solve it independently, D checks consistency.
6. **Calibrate difficulty from real runs.**
   - Pass-rate bands: easy ≥ 66.7%, medium 33.3–66.7%, hard < 33.3%.
   - A task at 0% is likely broken; one at 100% is too easy.
   - ui-cu's `in_band` gate does the same against a learnability band.
7. **Report statistically.**
   - At least 3–5 trials per model, with 95% CI or ± SE.
   - pass^k (all k succeed) for reliability, pass@k for capability.
   - Static and dynamic splits, and each time mode, reported separately.
8. **Version and protect.** Pinned images and dependencies, a canary string, fresh or held-out data (SWE-bench-Live, BrowseComp-Plus), and regrading through a separate verifier.

---

## 4. How the field handles worlds that change during an episode

- **Gaia2 / ARE (Meta)** is the closest prior art to our World Driver.
  - **Events:** every change is a timestamped, logged event on a DAG, with absolute or relative timing, conditional events and validation events.
  - **Time:** it passes whether or not the agent acts. By default the **clock pauses during model inference and then advances by the measured generation time**. An instant mode charges 1 s per action, and a wait tool jumps to the next event. The choice matters a lot: GPT-5 (high) goes from 0% to 34% on the Time split depending on the mode.
  - **Determinism:** fixed by the starting state and the seed.
  - **Verifier:** checks **only the agent's writes** against an oracle action DAG.
    - hard checks on ids, a soft LLM check on content
    - **causality:** the write's parent actions are already matched
    - **timing:** the write falls within a tolerance window
  - **Verifier quality:** 0.98 agreement with humans, against 0.72 for a plain LLM judge.
  - **Noise splits:** tool failures with p = 0.1, and 10 irrelevant events per minute. Ground truth stays the same, so no new annotation is needed.
  - **Reward hacking:** an RL policy learned to hack the judge, so a sanity check was added.
- **Simulated users and NPCs** (τ, τ², TheAgentCompany):
  - pin the model, temperature and persona
  - constrain them with tools and observable state; τ² cut simulator errors from 40–47% to 16% this way
  - measure the simulator's error rate
  - report pass^k
- **Live data** (MCP-Universe, Toolathlon): *dynamic evaluators* compute ground truth at grading time from the same source the agent saw, and avoid LLM judges because a judge's knowledge is static.
- **The pattern:** seed the world's randomness, control and record time, log every event, **grade against what actually happened in this run**, score only the agent's writes, and report several runs with pass^k.

---

## 5. Where our World Driver stands, and what to build

### 5.1 What we already have that most benchmarks lack

| Requirement | Our state |
|---|---|
| Seeded, replayable world | Seeded Poisson schedule per process; episodes recorded and replayable; checksums |
| Every system change labelled | Change log `author = world:<actor>` vs agent; full undo |
| Grade the agent, not the world | Impact report (target / related / context), and a `failed-because-of-world` verdict from a static baseline |
| Self-hosted apps, reset between trials | Sandboxes; undo to the start marker after every task run |
| Agent cannot reach the ground truth | API agent blocks `/api/sql`, the state endpoints, `/api/grade` and the change log |
| Solvability signal | Grade before (a null-work check on the start state), static baseline run |
| Recorded runs | `run.json` with steps, world events, grades, changes, LLM usage |
| Data provenance | Task sandboxes on the branch's own data, missing-id detection (`partial` / `data-mismatch`) |

### 5.2 Gaps against the standard, in priority order

1. **No reference solution (oracle).** Our "solvability" is an LLM agent that sometimes passes.
   - Standard: `solve.sh` scores 1, on every seed.
   - In a dynamic world the oracle must be **reactive**: read the current state through the app's API and act. Replaying recorded calls breaks when the world takes the slot first.
2. **Graders are static.** Branch graders pin literal ids (`TARGET_PROVIDER_ID = 3523`), so a fair agent fails when the world takes its target. Today we *diagnose* this, but the reward is still wrong.
   - Standard: compute the expected values from this run's world log (MCP-Universe, Toolathlon dynamic evaluators), and grade a database diff with C_expect / C_allow **restricted to agent-authored changes** (AppWorld + our labels).
3. **Task runs aren't reproducible in time.**
   - Task runs use `mode=live` on the wall clock, so world events land wherever they happen to relative to the agent's steps.
   - Standard: a declared clock policy, either ARE-style (clock paused during inference and advanced by generation time) or step-based. Plus a schedule keyed to virtual time, so the same seed and the same actions give the same world log.
4. **No negative controls in dynamic mode.** We grade the start state (a nop on a static world), but not:
   - the **world alone**, with no agent, which must not satisfy the grader
   - the **static oracle in a dynamic world**, which shows the task actually tests adaptation
   - **mutations**, such as duplicate writes or extra fields, which must be rejected
5. **One trial per run, no statistics.**
   - Needed: k trials across seeds; pass@1 ± SE, pass^k, pass@k
   - split by static vs dynamic, aim level and time mode
   - difficulty bands from pass rates
6. **Not packaged in Harbor format.** So no `harbor run` with Claude Code / Codex / OpenHands, no Daytona or Modal scale-out, no SkyRL or Tinker RL, no `lint` / `check` / `analyze`.
7. **Rewards are a single number.** Standard: a binary primary reward plus labelled sub-scores in `reward.json`, such as `goal`, `adapted_to_event`, `no_collateral`, `policy`, with `required-pass` gates.
8. **No event-reactive tasks.** Industry dynamic benchmarks (Gaia2) test reacting to events, for example "when Sofia replies, book the slot she picks" or "if the clinic cancels, rebook within the same week". Our world can generate exactly these, but our task generator writes static tasks.
9. **Simulated people aren't characterised.** Talk replies use gpt-4.1-mini at temperature 0, and they are recorded. Missing:
   - a measured simulator error rate (τ² style)
   - replay of recorded replies in a re-run (a cache keyed by seed and event)
   - a persona and tool constraints per actor
10. **Review and versioning are missing:** semantic versions for world and task, rubric and instruction hashes (as mcp-stg does), a canary string, held-out seeds, human review steps, an LLM spec/cheat check, and an exploit-agent pass.

### 5.3 Proposed design

**(a) A dynamic Harbor task** (`wd export harbor <clone> <task> --seed … --aim … --time-mode …`):
```
task/
  instruction.md                 # persona voice; the task, plus how to react to events (event-reactive tasks)
  task.toml                      # schema 1.4; [metadata] world_seed, intensity, aim, time_mode, world_version,
                                 #   rubric_sha256; network allowlist; separate verifier; artifacts below
  environment/docker-compose.yaml
    app      : pinned clone image (sha256) + task-branch data.db (sha256) — healthcheck /api/health
    world    : World Driver sidecar (seed, schedule, clock policy) — healthy after the schedule is built;
               control API reachable only from the verifier network
    main     : agent sandbox (shell + MCP tools for the app, or browser/CU)
  solution/solve.sh              # reactive oracle: reads state through the app API, handles the events
  tests/test.sh                  # loads artifacts: final_state, initial_state, world_log.jsonl, changelog
    grade.py                     # deterministic checks over the realised world; reward.json breakdown
    reward_criteria.toml         # LLM judge only for prose, run on agent-authored changes only
artifacts: final_state.json, initial_state.json, world_log.jsonl (events + virtual times + actor), dbchangelog
```

**(b) Fair grading in a moving world** (ARE + AppWorld + dynamic evaluators):
- Graders take `(initial, final, world_log, agent_changes)`. Expected values are **functions of the world log**. Example: "a draft for provider P in any slot that was open when the agent booked".
- The diff is split by author. C_expect and C_allow apply to agent changes only. World changes are never collateral damage, and never credit.
- Reactive criteria check **causality and timing**: the agent's write follows the triggering event, within a tolerance window.
- The LLM judge is used for prose only. It is validated on a human-labelled sample, and its precision and recall are reported.

**(c) Time policy** (declared per task):
- `paused` (default for evaluation): the world clock stops while the model is generating and then advances by the measured generation time, as in ARE.
- `step`: each agent action advances the clock by a fixed number of seconds; deterministic, for RL.
- `wall`: today's live mode, for demos only.

The schedule is keyed to virtual time, so the same seed, the same actions and the same policy give the same world log.

**(d) Validation gate per task** (CI, and the dashboard's "Validate" button):
1. oracle scores 1.0 on N seeds × aim levels
2. nop scores 0
3. the world alone scores 0
4. the static oracle in a dynamic world scores < 1 *when the task is meant to test adaptation*
5. mutation tests are rejected
6. `harbor lint` passes
7. an LLM spec and cheat review
8. an exploit-agent run
9. k model trials fall inside a difficulty band

**(e) Reporting:**
- the dashboard computes pass@1 ± SE, pass^k and pass@k
- static vs dynamic, per aim level and per time mode
- simulator error rate, LLM-judge agreement, tokens and cost

**(f) Task authoring from FEATURES.md and the world** (our differentiator):
- For each feature, generate (i) a static task, (ii) an **event-reactive variant**: pick a world process that touches the feature's tables and write the instruction so the agent must notice and handle it, and (iii) **noise variants**: irrelevant events, tool failures.
- Each comes with its reactive oracle and grader, and must pass the gate in (d).
- Unachievable variants ("the slot is gone: tell the user") cover WebArena-style N/A outcomes.

**(g) mcp-stg compatibility:** the same generator, `RL_ENV_CURRENT_DATE` and snapshot hooks. Add a `world` lifecycle hook (`populate` → `start_world(seed, policy)` → `snapshot` with `world_log`), so tax-practitioner-style worlds gain dynamics without changing their apps. The manifest already reserves `simulated_user`.

### 5.4 Roadmap

| Phase | Scope | Done when |
|---|---|---|
| 1. Controls + statistics | nop / world-only / static-oracle controls in `TaskRun`; k-trial jobs over seeds; pass@k / pass^k / SE in the dashboard; `reward.json` breakdown | Zocdoc's 24 tasks show oracle-free controls and k=5 stats |
| 2. Fair dynamic grading | actor-split diff (C_expect / C_allow on agent changes), world-log-aware graders, causality and timing checks; `paused` / `step` time policies, schedule on virtual time | The booking task scores 1.0 when the agent books another free slot, and identical world logs on re-run |
| 3. Oracles + Harbor export | reactive `solve.sh` per task (LLM-drafted, validated); `wd export harbor` with Compose app + world sidecar; `harbor run -a oracle/nop`, `harbor lint` clean | 10 Zocdoc tasks pass the validation gate under `harbor run` |
| 4. Dynamic task authoring | event-reactive and noise variants from FEATURES.md; difficulty bands; review workflow (author / independent solver / auditor) in the dashboard | A Zocdoc + Signal dynamic dataset, versioned, with a canary and held-out seeds |
| 5. Scale + RL | Daytona/Modal providers, SkyRL/Tinker rollouts, a simulator error-rate study, mcp-stg world hook | RL runs on the dynamic dataset; parity report |

---

## 6. Sources

**Harbor**
- https://www.harborframework.com/
- https://github.com/harbor-framework/harbor
- Docs: core-concepts, tasks/overview, tasks/configuration, tasks/verifier, tasks/multi-step, tasks/multi-container, tasks/solution, tasks/lint, rewardkit/quick-start, agents/pre-integrated-agents, agents/custom-agents, sandboxes/pre-integrated-sandboxes, jobs/run-a-job, jobs/configs, jobs/simulate-a-user, datasets/metrics, news/reward-hacking. The index is https://docs.harborframework.com/llms.txt
- Oracle and nop source: `src/harbor/agents/oracle.py`, `nop.py`
- Terminal-Bench 2.0 announcement: https://www.tbench.ai/news/announcement-2-0

**Benchmarks**
- Terminal-Bench 2.0: https://arxiv.org/html/2601.11868v1
- SWE-bench Verified: https://openai.com/index/introducing-swe-bench-verified/
- τ-bench: https://arxiv.org/html/2406.12045v1
- τ²-bench: https://arxiv.org/html/2506.07982
- WebArena: https://arxiv.org/html/2307.13854v4
- VisualWebArena: https://arxiv.org/html/2401.13649v2
- OSWorld: https://arxiv.org/html/2404.07972
- AppWorld: https://arxiv.org/html/2407.18901v1
- WorkArena: https://arxiv.org/html/2403.07718v5
- TheAgentCompany: https://arxiv.org/html/2412.14161
- GDPval: https://arxiv.org/html/2510.04374v1
- BrowseComp: https://openai.com/index/browsecomp/
- BrowseComp-Plus: https://arxiv.org/html/2508.06600v1
- MCP-Universe: https://arxiv.org/html/2508.14704v1
- MCP-Bench: https://arxiv.org/pdf/2508.20453
- Toolathlon: https://arxiv.org/html/2510.25726v2
- Gaia2/ARE: https://arxiv.org/html/2509.17158v2 and https://arxiv.org/html/2602.11964
- Vending-Bench: https://arxiv.org/html/2502.15840v1
- SWE-bench-Live: https://arxiv.org/html/2505.23419v1
- Online-Mind2Web: https://arxiv.org/html/2504.01382v4

**Guidance**
- ABC checklist: https://arxiv.org/html/2507.02825v5
- Anthropic, "Demystifying evals for AI agents": https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents

**Not confirmed from a fetched page:** Harbor v0.16.1 and Terminal-Bench 2.1's 26 changed tasks come from search snippets only.
