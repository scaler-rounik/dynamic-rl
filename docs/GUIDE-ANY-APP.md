# Make any app dynamic, end to end, from the dashboard

A step-by-step guide for taking any RL clone (any app in `../dynamic-rl/`) from "frozen" to a dynamic world with
trusted tasks, answer keys and Harbor packages, using only the dashboard (`wd dashboard` → http://127.0.0.1:8700).
Every step says **what to click**, **what it does**, **what you should see** and **what to do when it goes wrong**.
Every heading, field and button in the dashboard also has a **(?)** with its own explanation.

The worked example throughout is **Uber** (`rl_uber`), done on 2026-12-03; its real numbers are in
[the last section](#worked-example-uber-2026-12-03). Words are explained in [CONCEPTS.md](CONCEPTS.md); where files
go is in [OUTPUTS.md](OUTPUTS.md); Docker and Harbor in [DOCKER.md](DOCKER.md).

---

## 0. Before you start

| You need | Why | Check |
|---|---|---|
| The app's repo in `../dynamic-rl/<repo>` | The driver copies it; it never changes it | it has `backend/` (and `frontend/` for a website) |
| The app's data | Its `backend/data/data.db`: in git, on a task branch, or as a local file | if the repo keeps it out of git and the file is missing, run **`pnpm reset`** in the repo first (Uber needed this) |
| `.env` with `OPENAI_API_KEY` | The API agent, oracle drafting, explanations | dashboard Overview shows LLM calls; `wd llm test` |
| Docker Desktop running | Harbor and the Docker copy | Harbor page shows "Docker running" |
| The dashboard | Everything below | `.venv/bin/wd dashboard`, open http://127.0.0.1:8700 |

**Golden rules.** The repo in `dynamic-rl` is never modified (the driver works on a copy). Every change the world
makes is labelled and undoable. Only one job uses an app's copy at a time (runs, checks and oracle jobs queue).

---

## Stage A: make the app dynamic (the wizard: **Make app dynamic**)

### A1. Register
**Click:** Make app dynamic → step 1. Pick the repo, optionally a **variant** name (e.g. `tasks`), and the data:

| Data option | When | What happens |
|---|---|---|
| nothing | the repo keeps `data.db` in git | the copy uses the repo's own data |
| **Data ref** (a task branch) | the tasks were written for a branch's data (Zocdoc, Signal) | the copy uses that branch's `data.db` (`git show`, read only) |
| **Use the repo's local data.db** | the data is not in git (Uber: run `pnpm reset` first) | the sandbox, Harbor and Docker each take a read-only copy of the file |

**It does:** adds an entry to `clones.yaml` with free ports (web 31xx, API 81xx). The hint under the form tells you
which data option the repo needs.
**You see:** "Registered as `<repo>@<variant>` at http://localhost:31xx".

### A2. Start sandbox
**Click:** step 2 → Start sandbox (leave "API only" off to get the website).
**It does:** `git clone --local` of the repo into `.sandboxes/<name>/`, copies the data in, installs dependencies,
starts the API (uvicorn) and the website (`next dev`).
**You see:** "The app answers at http://localhost:31xx". First start: minutes (installs); later: seconds.
**If it fails:** the sandbox log is shown on the page; a page build error shows as a red chip on the clone page.

### A3. Init: learn the world
**Click:** step 3 → Run init.
**It does:** reads the app's tables, data and API; finds who the signed-in user is (the agent), the clock, the
other people, and the **processes** the world can run (8 kinds: arrival, take, advance, drift, expire, cancel,
cascade, talk). It also learns how the app itself writes rows (each write endpoint is called once as the user, then
undone) and which rows the grader tasks depend on.
**You see:** "World discovered: N of M processes on". Saved in `clones/<name>/world.yaml` (`generated:` part, rewritten
by every init; your changes go in `overrides:` and are always kept).
**Low-confidence processes start off** (e.g. price drifts at 0.55, below the 0.6 bar): see A6.

### A4. Open the live app and use the website once
**Click:** step 6 → Open live app (or the clone page → Open live app). Then **use the website** in that tab: open
the main pages a user or task would use (a store page, the ride booking screen, the trips/activity page...).
**It does:** the **live proxy** sits in front of the website. Pages opened through it refresh in place when the world
changes something. It also **remembers the reads the website makes that are not plain GETs** (GraphQL queries,
POST endpoints named like reads) in `clones/<name>/web_reads.json`, so the check can use them. And it remembers
**example writes**: what the website sends when you do something (book a ride, rate an order), at most 2 per
endpoint, with passwords, tokens and card numbers blanked, in `clones/<name>/web_writes.json`. Oracle drafting
(C1) copies them.
**Why it matters:** some apps read only through GraphQL or POST (Uber's ride list is
`POST /api/go/graphql {"operationName": "Products"}`). Without this step the check cannot see those changes. And
some writes carry values the API docs never explain (Uber's ride request sends the trip's phase durations, which the
grader checks); doing the action once in the website shows the oracle drafter the real values.
**You see:** the clone page's "Learned from the website" row (e.g. "16 reads · 1 example write").
**Afterwards:** a booking made by hand is a change in the app: press **Reset everything** before running tasks.

### A5. Check: prove each change is visible
**Click:** step 4 → Run check (or the clone page → Check). Tick "also drive the UI" for an on-screen check too.
**It does, for each process that is on:**
1. makes one real change, exactly as the world would (labelled `world:...`);
2. reads the app through its own API: GET endpoints, POST endpoints named like reads, and the website's remembered
   reads (A4), about 40 reads;
3. undoes the change and reads again twice (an answer that changes on its own is not evidence);
4. if a read differs with and without the change, that read is the **proof** (recorded, e.g.
   "`getCatalogPresentationV2` → `isAvailable` true → false");
5. while the change is in place: links between tables valid, statuses known, no server errors;
6. if nothing showed it, tries up to 5 different rows (many rows are on no page).

**Results:** `pass` (proved, used by the world) · `fail` (no read shows it: switched off) · `no target` (nothing to
change right now, e.g. no booked trip) · `not checked` (switched off). Saved in `clones/<name>/readiness.md`.
**What a pass means:** the change can be made from outside, keeps the data valid, is seen through the app's own API
by a user or agent, and can be undone exactly. It does **not** mean every page shows it (Uber's ride screen ignores
`isAvailable`) or that every row is visible.

### A6. Improve the check result
| Result | Typical cause | What to do |
|---|---|---|
| fail on a change you know the website shows | the website reads it in a way the check did not try | A4: open that page through the live proxy, then Check again |
| fail, "none of N reads differs" | the value is computed in code, or never shown | nothing to do from outside: note it for the app's team (readiness.md says why) |
| `no target now` | nothing to act on yet (no booked trip, nothing due) | create it in the website (e.g. reserve a ride), Check again, then **Reset everything** |
| a process you want is **off** | init was not confident (prices: 0.55 < 0.6) | clone page → World → "Show the processes that are off" → **Turn on**, then Check |
| a price stored as text ("$20.94") | handled: drift keeps the format | turn the `drift:...` process on and Check |

### A7. Watch it live
**Clone page → World:** each process has **Fire now**. The **Aim** box (SQL on the process's table, e.g.
`id = 1`, `display_name = 'UberX'`, `store_id = '...'`) picks the row. Keep the website open in another window:
the page updates in place within a few seconds (if the tab was in the background, it catches up when shown).
**Start a live world** (clone page) runs every proven process on its own schedule (busy × N speeds it up).
**Undo:** **Reset world** undoes every world change; **Reset everything** also undoes your own changes in the
website (a booking, a cart). A task run refuses an app with leftover changes, so reset before running tasks.

---

## Stage B: run tasks in the moving world

### B1. Sync the tasks
**Click:** clone page → Task branches → **Sync tasks from branches** (run it again once the app is running).
**It does:** mirrors the `atomic-feature-tasks/*` branch's tasks and graders (read only) and checks each task's
rows and pages exist in this data. **ok** = all exist; **partial** = some are missing (the task may still run;
UUIDs split into pieces can show up as false "missing" ids).

### B2. Run one task
**Click:** Tasks → tick a task → **Run once in the dynamic world**. Settings:
- **Who does it:** API agent (an LLM using the app's API), the oracle, or you by hand in the browser;
- **Where it runs:** Mac copy (default) or Docker copy;
- **World on**, **Aim** (`light` = a few changes aimed at the task's rows early), **Busy** (×6 default), **Seed**;
- **Static baseline** (same doer, world off), **Negative controls** (the world alone must not pass), **Fair grade**;
- **Time policy:** `step` (each call moves the world 10 s; replayable) is best for comparing runs.

**It does:** grade the start (nop control), start the world, let the doer work, grade, fair grade (undo the world's
changes and grade again), static baseline, world-only control, explanation, then undo everything.
**You see (run page):** Before → After → Static → World only → Fair; the Fair grade card (raw, neutral, met a
changed world, collateral); the reward breakdown (`reward.json`); a timeline of every agent call and world event.

### B3. Evaluate (many runs)
**Click:** Tasks → tick tasks → **Evaluate: k runs per task**. Gives pass@1 ± error, pass@k, pass^k, the world's
effect, difficulty bands. One run proves little: Uber's cart task passed with the world on and failed with it off,
only because of the agent's own luck with the API.

---

## Stage C: answer keys (oracles)

### C1. Write an oracle
**Click:** Oracles → (clone) → the task's **Write** (or "Write oracles for every task not validated"). Choose the
**Drafting model** (default from `llm.yaml`; **gpt-4.1** for hard tasks).
**It does:** the LLM writes `solve(api)`, a small program that does the task through the app's API **and reacts** to
what the world changed (it re-reads instead of replaying). It is shown the task, its grader, the API, a passing
agent run when there is one, and the website's **example writes** (A4) on the task's endpoints. Then the **gate**
tests it for real:
1. world off → must score 1.0;
2. world on at aims light and heavy × 2 seeds (step time) → each must be a fair pass;
3. nop and world-only controls → must stay below 1.

A failing round goes back to the LLM with the evidence (the grader's criteria, the oracle's calls with the **shape**
of each answer, what it returned, its error), up to the number of drafts.
**You see:** the oracle page: the gate tiles, gate runs, the code, the drafts table. Status `validated` or `failed`.
**If it keeps failing:** read "Evidence of what failed" and the drafts' results; **Repair** (more rounds) or **Write
a new one** with **gpt-4.1**. A long API answer is the usual cause (Uber's menu item keeps its options in
`customizationsList`, 9 000 characters in).

### C2. Why oracles matter
A validated oracle proves the task can be solved even while the world moves; the nop control proves it can be
failed. Together they show the task and grader are sound, so an agent's failure is the agent's.

---

## Stage D: Harbor (share the tasks)

### D1. Build the images
**Click:** Harbor export → (clone) → **Build images**.
**It does:** builds two Docker images: the **app** (the clone's backend with its data) and the **world sidecar** (this
driver). Reused when nothing changed; rebuilt when the driver or the clone changed.

### D2. Export
**Click:** Harbor export → section 2 → pick world seed, aim, busy, time policy → **Export**. Only tasks with a
**validated** oracle are exported (with `harbor lint`).
**It does:** writes one Harbor task folder per task in `exports/harbor/<clone>/`: `instruction.md`, the environment
(three containers: app, world, the agent's `main`), `tests/` (the grader, fair verdict) and `solution/` (the oracle).

### D3. Run
**Click:** section 3 → agent **oracle** (must score 1.0 on every task), then **nop** (must score 0.0). Any agent Harbor
knows (Claude Code, Codex...) can be run the same way with its own key.
**It does:** for each task Harbor starts the three containers fresh (you see them in Docker Desktop for ~40 s), runs
the agent, grades, deletes the containers. Results per trial: `runs/harbor/<job>/<trial>/verifier/reward.json`.

---

## Stage E (optional): Docker copy, variants, review, datasets

- **Docker copy** (clone page → Docker): the same app as containers beside the Mac copy; runs can choose it.
- **Variants** (phase 4): event-reactive (something happens mid-task that the answer depends on) and noise (10% of
  calls fail) versions of validated tasks. **Review**: author → gate → independent solver → LLM audit → a person's
  decision. **Datasets**: frozen versions with a canary and secret held-out seeds, exported for Harbor.

---

## Troubleshooting (learned on Uber)

| Symptom | Cause | Fix |
|---|---|---|
| Register: "no backend/data/data.db" | the repo's data is not in git and the file is missing | `pnpm reset` in the repo, then tick "local data.db" |
| Check: 0 passes, "none of 13 GET endpoints" | the app reads through POST (`/getStoreV1`) or GraphQL | handled for POST reads; for GraphQL, A4 (use the website through the proxy) |
| Check: a body field like `storeUuid` never filled | the API's id name differs from the column (`store_id`) | handled (`…Uuid` = `…_id`, nested fields filled) |
| Check fails on a store item that the store page shows | the check picked an item no page lists | handled (5 rows tried); Check again |
| Live page does not change | the change is not on that page, or the tab was hidden | look at the proof in readiness.md; bring the tab to front |
| UI shows nothing though the API changed | the website ignores that field (Uber ride screen ignores `isAvailable`) | an app gap: report it; agents still see it |
| Task run refuses to start | leftover changes in the app | Reset everything |
| Oracle "failed with the world off" 3× | wrong field names in long answers | Repair (sees answer shapes) or Write a new one with gpt-4.1 |
| Harbor oracle < 1.0 | the image is older than the oracle or the world | Build images again, Export, Run |
| Oracle fails on a field the grader checks but the API docs do not explain (Uber's trip `phase_schedule`) | the drafter cannot guess values the website fills in | do the action once in the website through Open live app (the proxy records it in `web_writes.json`; the clone page counts it), Reset everything, then Write a new one |

---

## Worked example: Uber (2026-12-03)

Clone `rl_uber@rehearsal`: Uber's code with its local `data.db` (232 MB, after `pnpm reset`), web :3112, API :8112.

| Step | Result |
|---|---|
| Register + sandbox | registered with "local data.db"; app and website up in 16 s |
| Sync tasks | 103 tasks: 50 ok, 53 partial |
| Init | 12 processes (7 on); after the money-text fix, 13 (`drift:fares.fare` added) |
| Check (start) | 0 of 7 (Uber reads through POST and GraphQL) |
| Check (end) | **8 of 11**: menu item sells out, new store review, ride type unavailable, fewer seats, ride price, menu price, grocery price, driver cancels a reserved ride |
| Not proven | add-on prices (only on one item's page), product seat count (never shown), trip expiry (Uber's own clock) |
| Can't be done from outside | UberX's own price, surge banner, moving cars, ETAs (computed in code each request) |
| Live on screen | Chopped Cheese → "Unavailable"; Black SUV $18.10 → $17.61 → $17.29; upcoming ride → "Canceled" |
| Task run (cart, agent gpt-4.1-mini, world on, step) | `passed-despite-world`, fair 1.0, world changes 10 (3 on the task's rows before the agent wrote), static baseline 0.0 (agent's own API trouble) |
| Oracles (4 tasks) | **4 validated**, each gate: world off 1.0, nop 0.0, world-only 0.0, world on 4/4. *Favourite a store*: gpt-4.1-mini, 3rd draft. *Add Chopped Cheese to the cart*: gpt-4.1-mini failed 6 drafts (read options from the wrong field, `customizations` instead of `customizationsList`); gpt-4.1 passed on its 3rd draft once repairs saw answer shapes. *Rate the store*: mini failed 3 (its call wiped the courier's feedback, which the grader forbids); a gpt-4.1 repair passed on round 2. *Request a ride*: 6 drafts failed (the grader needs the new trip's phase schedule; the oracle sent `phaseDurationsMs: {}`). Then one ride was booked by hand through Open live app, so the proxy recorded the website's request (`DISPATCHING 10000, ACCEPTED 20000, IN_PROGRESS 10000` ms); after Reset everything, gpt-4.1 passed on its **first** draft with those exact values |
| Harbor | images: app 1.65 GB (reused), world 244 MB (rebuilt after driver changes, `ce493a0cb9c4`). Export 4 tasks, `harbor lint` ok ×4. **oracle 4/4 = 1.0**, **nop 4/4 = 0.0**; trials ~40 s each, 3 at a time; folders `exports/harbor/rl-uber-rehearsal/`, results `runs/harbor/20261203-175834-…-oracle`, `…-180059-…-nop` (the first run, with 3 tasks: `…-171706-…-oracle`, `…-171907-…-nop`) |

Driver improvements made for Uber (they help every app): POST reads; `…Uuid` = `…_id`; nested body fields; reads
remembered from the website (GraphQL); 5 rows per check; prices stored as text; the Turn on/off switch; Reset
everything; the live page catching up after being hidden; oracle repairs that see answer shapes; a drafting-model
choice; a local `data.db` as a data source; example writes recorded from the website, which oracle
drafting copies.
