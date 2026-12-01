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
- [ ] M2 discovery, `world.yaml`, fingerprint
  - Zocdoc: done (`clones/rl_zocdoc/`)
  - Slack: blocked on its DB (see below)
- [x] M3 write templates, change labelling (`undo.Writer`), protected set
  - Zocdoc: 14 templates learned and 11 skipped with reasons; 24 tasks → 19 protected rows
- [x] M4 engine: live, episode, recording, reset, replay, fire
  - Zocdoc episode seed 42 ×2 gives identical per-table checksums; replay gives 0 mismatches
  - live mode at speed 60 works; reset brings the change log back to 0
- [ ] M5 live-update proxy + human demo on both clones
  - proxy done (`wd proxy`, `wd run --port`); pytest covers pass-through and injection
  - Zocdoc demo (`scripts/ui_demo.py rl_zocdoc`, `clones/rl_zocdoc/demo.yaml`):
    - slots tile 5→3 in 1.3 s; bell 2→3 in 1.8 s; no reload; screenshots in `runs/demo-rl_zocdoc-*`
  - Slack: blocked on its DB
- [ ] M6 readiness check + `readiness.md` (+ `--ui`)
  - Zocdoc: 5/5 processes pass through the API (exact diffs), and 5/5 on screen through the proxy with no reload;
    `clones/rl_zocdoc/readiness.md`
  - A missing target is set up the way the agent would (a learned write template, undone afterwards);
    time-gated processes fire at their due time
  - Slack: blocked on its DB
- [x] M7 LLM layer + talk
  - `llm.yaml` (openai `gpt-4.1-mini`; key only in `.env`); `wd llm test` answers valid JSON in about 2 s
  - text source `llm`: episode text generated up front and cached by (seed, event id); a real LLM review on Zocdoc worked
  - `talk` discovered from data (message table + container with membership + optional mentions), on only with an
    LLM; tested end to end with a fake LLM (DM + mention, only the replier's own conversation is shown)
  - Slack talk not run live yet (no DB)
- [ ] M8 generality pass + `REPORT.md`

## Running sandboxes (local only)

| clone | api | web | how |
|---|---|---|---|
| rl_zocdoc | 8101 | 3101 | `scripts/sandbox.sh rl_zocdoc 8101 3101`; proxy `wd proxy rl_zocdoc --port 9080` |

## Open questions to the user
- **Slack DB** (asked 2026-12-01): the DB comes from a Google Drive zip (~84 MB, link in `rl_slack/README.md`) and is not in the repo. Options:
  1. the user downloads it and gives a path;
  2. I download it in the browser pane, with their OK;
  3. I build a stand-in with the random seeder.
  Also check whether that DB contains the `dbchangelog` triggers; Slack never installs them itself.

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
