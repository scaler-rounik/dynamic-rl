# World Driver: progress

> Resume rule: re-read `docs/TASK.md` (the user's brief) and this file, run `.venv/bin/wd baseline verify`,
> then continue from the first unchecked item. Update this file at each milestone and commit.

## Ground rules in force
- Nothing under `~/codingplayground/dynamic-rl/` is ever modified. Use read-only git with `--no-optional-locks`.
- Clones run only from `.sandboxes/<clone>` via `scripts/sandbox.sh <clone> <api> <web>`.
- Commits here are made by the agent at each milestone, as the user asked. No remote.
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
- [ ] Phase 3: reactive oracles + `wd export harbor`
- [ ] Phase 4: dynamic task authoring (event-reactive and noise variants) + review workflow
- [ ] Phase 5: scale + RL

## Running sandboxes (local only)

| clone | api | web | how |
|---|---|---|---|
| rl_zocdoc | 8101 | 3101 | `scripts/sandbox.sh rl_zocdoc 8101 3101`; proxy `wd proxy rl_zocdoc --port 9080` |
| rl_slack | 8102 | 3102 | `scripts/sandbox.sh rl_slack 8102 3102 ../dynamic-rl/rl_slack/backend/data/data.db`; proxy `wd proxy rl_slack --port 9081` |
| others | 8103–8110 | – | `API_ONLY=1 scripts/sandbox.sh <clone> <api> <web>` (started and stopped by scripts/generality.py) |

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
