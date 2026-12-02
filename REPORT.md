# World Driver: report (2026-12-01)

## Done means, checked

| item | status | evidence |
|---|---|---|
| All clone repos identical to their baselines | **yes** | `wd baseline verify`: 12/12 ok after every milestone. `rl_slack` was re-baselined once, after **your own** `pnpm reset` there (new `data.db`, `pnpm-lock.yaml`, `__pycache__`); nothing else ever differed. |
| No LLM key: init, check, run live, run episode --seed 42, replay, reset work for Slack and Zocdoc | **yes** | `scripts/nokey_check.sh` (key blanked): see "No-key runs" below |
| Through the proxy a human sees changes with no manual refresh, with screenshots | **yes** | Zocdoc: slots 5→3, bell 2→3 (no reload). Slack: new message, unread badge 17→18, presence away→active, each after the live script's own idle reload (Slack turns focus re-fetch off). `runs/demo-*/` |
| Same seed twice → identical changes; `wd replay` reproduces a run | **yes** | Zocdoc and Slack: identical per-table checksums for seed 42; replay 0 mismatched events, checksums match |
| Every driver change-log row labelled `world:<actor>`, no agent/human row is | **yes** | `undo.Writer` labels exactly the rows its statements produced (matched by table + rowid after a pre-write marker); tests cover an agent write interleaved with a driver write |
| `readiness.md` for both clones lists every process with evidence | **yes** | `clones/rl_zocdoc/readiness.md` (5/5 API, 5/5 on screen), `clones/rl_slack/readiness.md` |
| pytest: classifiers, schedule determinism, template parameterisation, undo, proxy injection, overrides kept, no-key mode | **yes** | 22 tests, plus a live Zocdoc test when its sandbox is up |
| README: install, commands, files; a new clone needs only a `clones.yaml` entry | **yes** | `README.md` |

## Zocdoc (`rl_zocdoc`, health, frozen clock at 2026-07-23 00:00 UTC)

- **Discovery:**
  - agent `patient_users#1`, from the config's `external_id`;
  - 9 processes, 5 on: `take` (slots), clinic `cancel` + `cascade` notification, `advance` to completed once due,
    review `arrival` (copies bump `providers.review_count`);
  - drifts on provider ratings are off (confidence 0.4).
- **Templates and protection:**
  - 14 learned, 11 skipped with reasons;
  - booking confirm is learned with all its side effects (appointment, 3 tasks, care team, notification, draft deleted);
  - protected set: 24 tasks → 19 rows (e.g. providers 3523 and 3098 named by graders); their slots are never taken.
- **Readiness: 5/5 pass via the API with exact diffs, and 5/5 on screen through the proxy**, e.g.:
  - `take`: `availability[0].slot_count 8→7`;
  - `cancel`: `[1].status 'upcoming'→'canceled'`.

  A missing target (no upcoming appointment in the seed) is set up the way the agent would, through the learned
  booking template, and undone afterwards.
- **Episodes:** seed 42 run twice gives identical checksums; replay 0 mismatches; reset returns the change log to 0.
- **LLM:** a new review written by `gpt-4.1-mini` was labelled `world:reviewer-21` and logged without the key.

## Slack (`rl_slack`, chat, real-time clock, `refresh: reload`)

- **DB:** from your `pnpm reset`, copied into the sandbox: 8 users, 577 messages, 16 channels.
  - The configured persona `UI1KYHGVEVM` is not in it, so the agent comes from Slack's own `GET /api/auth/me`
    (Stephanie Cochran).
  - Her `members` rows count as the agent too (alias rows).
- **Change log:** Slack's start scripts never install the change-log triggers (a template request).
  The sandbox installs them with Slack's own `scripts/generate_dbchangelog_triggers.py`; the repo is untouched.
- **Discovery:** 18 processes, 16 on before readiness:
  - presence `advance`;
  - `expire` on `statusExpiration` and on DND/snooze ends;
  - arrivals of messages and reactions; a message arrival copies the mentions and activity notifications written
    with it;
  - `talk` on messages (DMs via `conversation_members`, channels via `channel_members`, `mentions`).
- **Readiness:** 3/15 pass via the API (presence `ACTIVE→AWAY`, messages, reactions). The others either change rows
  the agent's account cannot see (another member's new channel, someone else's DM or saved item), so the API
  correctly does not show them and they are disabled, or are `expire` with no target: Slack's clock is real time,
  so stored ends pass on their own unless `--speed` > 1.
- **On screen (`demo.yaml`, 3/3):**
  - new message in the open channel;
  - sidebar unread `design 17→18`;
  - Kimberly Stout's presence dot away→active.

  Each appeared after the live script's idle reload.
- **talk (real LLM):** the agent DMed Jennifer Boyle. About 30 s later she answered "Hi! I'll send over the latest
  Q3 security review deck shortly.", labelled `world:member-03807719…`. She saw only that DM; the call is in
  `llm.jsonl`.
- **Episodes** (`--start 2026-12-01T15:00:00Z`): seed 42 twice gives identical checksums (121 world changes);
  replay 74 events, 0 mismatches; reset clean.
- **Protected set:** 3,116 tasks → 0 rows. That is correct for this DB: the tasks name ids from the Drive DB, which
  this seeded DB does not have. With the real DB, re-run `wd init rl_slack`.

## Update after the first live try (2026-12-01, evening)

The user opened Slack through the proxy, texted Jennifer and saw no reply, no activity and visible page reloads.
What was wrong, and what changed:
- **No reply, nothing popping up:** the world engine (`wd run`) was not running; the proxy alone only refreshes
  pages. Now: `wd run rl_slack --mode live --busy 6` is running. `--busy` multiplies rates for demos; the packs
  keep realistic numbers.
- **Activity in the right place:** arrivals now land mostly where the agent can see them (pack `visible_share`;
  chat 0.85), using the conversation membership tables.
- **Visible reloads:** pages now refresh their data **in place, like HMR**. live.js finds the app's own React Query
  client in the running React tree and calls `invalidateQueries()`; SWR apps re-fetch on online/focus events.
  A full reload is only a last resort for an app where neither exists. The version the page polls counts only the
  world's changes, so the person's own clicks never trigger anything.
- **Verified live in the browser pane:** the agent DMs Jennifer, and her LLM reply ("Hi! Yes, 4 PM still works for
  me. See you then.") appears in place about 30 s later. The DM badge and `random` unread 17→18 update on the open
  page; the page never reloaded (a marker set on the page survived, and navigation type stayed `navigate`).
- **"1 Issue" in the Next.js dev overlay:** a pre-existing bug in Slack itself, not the driver's. It appears
  identically on `localhost:3102` without the proxy and with no driver rows in the DB.
  - Root cause: the backend (`app/api/messages.py`, `format_reactions`) groups reactions by emoji and returns
    `{value, count, memberIds, memberNames}` with no `id`, while `frontend/components/reactions.tsx` renders each
    group with `key={reaction.id}`. So every key is `undefined`.
  - Fix: one line, `key={reaction.value}` (unique per group). The API's shape stays as it is.
  - Patch: `patches/rl_slack-reaction-keys.patch`. Verified in the sandbox copy with a fresh browser: 1 warning
    without it, 0 console errors with it. `git apply --check` passes against `rl_slack`. Not applied to the repo:
    the user applies it.
- **Lost DM:** the user's earlier DM was most likely undone by one of my test resets, which rolled back every change
  since a run began. Now `wd reset <run>` undoes only the world's changes by default; `--all` (an episode reset)
  also undoes people's changes and reports how many.

### @channel and "please react" (same evening)

The user's `@channel ... react to this message` in Acme `#general` got no response. Causes and fixes:
- **Wrong mentions table:** talk discovery picked `activity_notifications` (first alphabetically) instead of
  `mentions`, so @-mentions never addressed anyone; only DMs worked. It now prefers a table named for mentions and
  its direct message link (`mentions.messageId` → `mentionedMemberId`).
- **Timing race:** Slack writes mention rows just after the message. The engine now decides who is addressed 1.5 s
  after an agent message.
- **Broadcasts:** an @channel/@here (more than two people mentioned) gets at most two seeded responders, not
  everyone.
- **React action:** talk can now **reply, react, or do nothing**. React exists when a reaction-like table is found
  (`reactions`: message link, person, short value); the choices are the 12 emojis people use most.
- **Verified live:** "@channel quick check: please react with an emoji if you can make the 3pm demo". Two members
  reacted 👀 (LLM decisions logged), and the chip showed "👀 2" on the open page with no reload.
- **Driver bug found and fixed:** text with `:word:` (emoji codes) was stored with a stray backslash (`\:star:`).
  SQLAlchemy reads `:word` in literals as a bind, and its `\:` escape cannot express `:star:`. Literals now spell
  such colons as `char(58)`, exact through the real endpoint. 195 reactions and 175 activity rows in the Slack
  sandbox had been corrupted by earlier undos; they were repaired (the original DB has none) without leaving
  change-log noise. Zocdoc had none.

### Faster replies, and replies in the right voice (same evening)

The user asked for quicker replies. Changes:
- **`wd run --reply-in MIN-MAX`** (seconds): people answer within that window instead of the pack's realistic
  delay (minutes). The delay is drawn from the run's seed, so episodes still replay. Demo:
  `wd run rl_slack --mode live --busy 6 --reply-in 3-8`. The settle time before deciding who is addressed is 1.5 s.
- **Measured live:** Jennifer's replies landed **5.3 s** and **6.3 s** after the agent's DM (DB timestamps), on the
  open page, with no reload. The LLM call itself takes ~1.5–1.9 s; the page shows it within its 2 s poll.
- **Bug found and fixed, people's names:** a Slack `members` row has no name; the lookup followed its first link
  with any name column, which is the **workspace** ("TechStart Inc"). So the LLM was told "You are TechStart Inc"
  and both sides of the DM were "TechStart Inc", and Jennifer replied "Hi Jennifer, just checking in…" as if she
  were asking. Name lookup now prefers links to a people table (one with email/username/first or last name/phone/
  password columns) and falls back across name columns when one is empty. Now: "You are Jennifer Boyle", the agent
  is "Stephanie Cochran", and she answers Stephanie. Test added.
- **Bug found and fixed, arrival authors:** arrivals could post as someone who is not in the conversation (two
  strangers' messages appeared in the agent–Jennifer DM). An arrival into a conversation now picks its author from
  that conversation's members, never the agent; with no other member it does nothing. Test added.
- **Placeholders:** one reply said "[insert link]". The actor prompt now forbids placeholders; the same request now
  gets "I'll send you the link to the Q3 security audit doc shortly."
- Each fix was followed by `wd reset rl_slack` (world-only), so the user's own messages stayed.

## Fully dynamic tasks and the dashboard (2026-12-01, night)

The user's direction: the world must be allowed to hit grader tasks (that is what dynamics are for), with the
impact shown, not prevented. Built: `wd run --unprotected` + `wd impact`, task sandboxes, the API agent, task runs
with explanations and FEATURES.md suggestions, task generation from FEATURES.md, metrics, and `wd dashboard`.

**Finding: branch tasks only fit their branch's data.**
- Zocdoc: the task branch has its own `data.db`. `main`'s newer `data.db` renamed every provider
  (provider 3523 is "Dr. Arash Nassim Yazd" on the branch, "Dr. Jim Smith" on `main`), so on `main` the agent
  cannot find who the task names. Schemas are identical (same migration), so `rl_zocdoc@tasks` runs `main`'s code on
  the branch's data (`git show`, read-only). The branch's own code was tried first and is not usable today: it freezes
  only `utcnow()`, so `date.today()` is the real date and every slot (July/August 2026) looks past.
- Slack: its 3,116 tasks name ids (`C1NOP8IO3IR`, `UI1KYHGVEVM`) that neither `main`'s seed nor the branch makes;
  the data they were written for is not in git. Slack tasks are marked `data-mismatch` until that `data.db` is given.
- `protected.json` now records, per task, target ids and page slugs missing from a sandbox's data: on `main`'s data
  6 of Zocdoc's 24 tasks are `partial`; on the branch's data 23 are `ok` (1 names a member id that is typed, not stored).

**Measured task runs (Zocdoc, `rl_zocdoc@tasks`, task 05e9ded4 "start a booking with Dr. Arash Nassim Yazd"):**

| world | aim | world changes | impact | agent | after | static baseline | verdict |
|---|---|---|---|---|---|---|---|
| on | heavy (60 per process) | 61 | target | booked 9:00 Jul 24 | 1.0 | 1.0 | passed-despite-world |
| on | all (drain first) | 234 | target | no open slot left | 0.0 | 1.0 | **failed-because-of-world** |

The second run's explanation: other patients took every slot just before the agent acted; the agent correctly
reported no availability; the grader requires a draft for that provider. Suggested FEATURES.md change for the
feature: accept the agent's correct handling when no slot is left, or pick targets the world cannot use up
(shown as a diff; the suggested file is downloadable). Each run undid everything it and the world did.

**A new app made dynamic through the dashboard API (no terminal):** `rl_signal` (Signal, not registered before):
register → sandbox (3120/8120) → init (7 processes; 19 write templates learned; 85 tasks found on its
`atomic-feature-tasks/signal-29th-june-…` branch) → check (3/6 pass: new conversations, messages, stories visible
through its own GET endpoints; the 3 expiry processes had nothing to expire yet) → task sync (43 ok, 42 partial on
`main`'s data) → fully dynamic world + live proxy (http://localhost:9100). Within 8 s its impact tracker showed
3 tasks with related rows and 15 with context changes.

**Also fixed:** the dashboard reaps the processes it started (a stopped sandbox lingered as a zombie and looked
alive); API-only registry entries (`url` on an 81xx port) start backend-only; new registrations avoid every port in
the registry. FEATURES.md suggestions keep the section generic (the model had put this task's provider id into
the feature's example grader) and the section swap keeps blank lines and the file ending.

### Signal's page did not build (2026-12-02)

The user started Signal from the dashboard and its page showed a Next.js build error: `Module not found: Can't
resolve 'fs'` in `lib/dateOverride.ts`, imported from `instrumentation.ts`. Cause, in `rl_signal` itself: since
"fix: run the app clock on the frontend server too (#43)" (2026-11-29), `instrumentation.ts` returns early when the
runtime is not Node and then imports `lib/dateOverride.ts` (which uses `fs`); webpack also builds instrumentation
for Edge and still follows that import. Signal's own `./run.sh --dev` runs the same `next dev`, so it fails the same
way; the sandbox was at the repo's HEAD (2768695).
- Tested in throwaway copies: Next.js's documented pattern (the import inside `if (process.env.NEXT_RUNTIME ===
  'nodejs') { ... }`) builds on webpack (HTTP 200); the unchanged code also builds on Turbopack.
- Fix for the repo: `patches/rl_signal-instrumentation-edge.patch` (`git apply --check` passes; not applied).
- Until then: `turbopack: true` for `rl_signal` in `clones.yaml` (the sandbox runs `next dev --turbopack`; the code
  is unchanged). Signal's page now renders through the live proxy (http://localhost:9100) with no console errors.
- The dashboard now loads each running clone's web page too and shows "page build error" with the message; before,
  it only checked the API, which answered while the page was broken.

### Signal: replies, groups, polls, and a world you can see (2026-12-02)

- **No reply to a DM:** Signal keeps a direct chat's other person on the conversation (`contact_id`), with no member
  rows, so nobody was addressed. A conversation's people are now its member rows plus anyone the row points at.
  Replies are built from a real message someone else wrote (Signal marks the agent's own "outgoing").
- **"Where are the other changes?"** Two causes. (1) The chat pack's day is US East: at 07:00 UTC it was 3 a.m.
  there (activity 0.01), so no arrivals were scheduled. At the user's word the day stays, with a floor: no hour
  drops below 20% of the busiest (`activity_floor` per pack); the night hour then had 25 events instead of 0.
  (2) New messages *were* arriving but invisibly: Signal sorts by `timestamp`, which equals `sent_at` (and
  `received_at`) in 99.8% of rows, and the driver only moved `sent_at`, so new rows sorted into September, and the
  chat list never moved. The driver now learns such "twin" time columns per table from the seed rows (Signal:
  `timestamp`, `received_at`; Zocdoc reviews: none) and moves them together; a new message in a conversation also
  updates its `last_message_*` preview and `unread_count`, like the app does.
- **Groups:** a message to a small group (under 8 people) is answered by up to two members (reply, react, vote or
  nothing); bigger channels still answer only mentions. Several messages in a row get one answer per person, to
  the latest, and the prompt names the exact message to respond to.
- **Polls:** stored as JSON on the message (`question`, `options`, `votes`). Responders see the poll and can vote; a
  vote is written in the shape of the stored votes (`from_id`, `from_name`, `option_indexes`, `voted_at`), re-read
  just before writing so votes never overwrite each other. Verified on screen: "What time for the walk?" 6 pm 1,
  7 pm 1; replies and new messages appear at the bottom, the chat list moves, nothing reloads.

## No-key runs

With the key blanked (`OPENAI_API_KEY=`, which the driver treats exactly like no key), via `scripts/nokey_check.sh`:

| step | rl_zocdoc | rl_slack |
|---|---|---|
| `wd llm test` | "no LLM configured… talk is off" | same |
| `wd init` | ok: 14 templates, 24 tasks → 19 protected rows | ok: 24 templates; `talk:messages` generated **off** |
| `wd check` | 5/5 pass | 3/14 pass (same as with a key; talk is not checked) |
| `wd run --mode live --speed 60 --duration 2m` | ok (2 events), then `wd reset` | ok (5 events, 7 world rows), then `wd reset` |
| `wd run --mode episode --seed 42` twice | **identical** checksums; no LLM text used | **identical** checksums (`--start` fixed); no LLM text |
| `wd replay` | 7 events, 0 mismatched, checksums match | 74 events, 0 mismatched, checksums match |
| `wd reset <run>` | back to start, 0 errors | back to start, 0 errors |

The first no-key Slack `init` stopped on a safety assertion: the Slack page I had open in the browser pane kept
writing (marking channels read), so the change log moved during learning. That assertion is now an informative note.
Learning only undoes what happens inside each of its own calls; changes made by others between calls are left alone,
and `wd check` likewise undoes only its own rows. The rerun completed.

## Generality pass (M8): `wd init` + `wd check` on the other 8 clones

Each ran from a backend-only sandbox (`API_ONLY=1`; `--ui` needs the frontend and was not run here). Clones whose DB
is not in git were seeded inside the sandbox with their own `migrate.sh` + `seed.py`; Uber's gitignored DB was
copied byte for byte.

| clone | category | agent | clock / refresh | processes (on) | templates learned / skipped | protected (tasks → rows) | readiness: pass / no target / fail |
|---|---|---|---|---|---|---|---|
| rl_bill | payables | users | real / focus | 71 (54) | 72 / 207 | 386 → 307 | 33 / 8 / 13 |
| rl_rentcafe | travel | renter_profiles | real / focus | 8 (1) | 8 / 29 | 313 → 55 | 1 / 0 / 0 |
| rl_unity | mobility | none | real / reload | 5 (1) | 27 / 67 | 230 → 213 | 1 / 0 / 1 |
| rl_uber | mobility | users | real / focus | 12 (7) | 10 / 63 | 103 → 91 | 0 / 2 / 5 |
| rl_wexbenefits | chat | members | real / focus | 3 (1) | 11 / 28 | 189 → 60 | 0 / 1 / 0 |
| rl_charlesschwab | finance | clients | real / focus | 113 (21) | 38 / 167 | 2444 → 450 | 6 / 13 / 3 |
| rl_booking_com | generic | none | real / focus | 14 (4) | 20 / 73 | 102 → 33 | 1 / 2 / 2 |
| rl_fandango | ticketing | users | running / focus | 25 (14) | 14 / 17 | 134 → 50 | 3 / 3 / 8 |

- **rl_bill** passes: `advance:invoices.status` (1 rows; GET /api/approvals/bills shows it: .items: 12 items -> 5 items (+21 more)); `advance:payments.status` (1 rows; GET /api/bills/92 shows it: .payments[0].status: 'processing' -> 'paid' (+13 more)); `arrival:approval_group_members` (1 rows; GET /api/approval-groups shows it: .items[1].members: 3 items -> 4 items (+2 more)); `arrival:bill_events` (1 rows; GET /api/bills/629/audit-trail shows it: .items: 2 items -> 3 items)
- **rl_bill** other results: 8× no target: the clone's own clock already covers this time; 3× fail: 1 rows written; none of 183 GET endpoints read differs; 2× fail: 1 rows written; none of 184 GET endpoints read differs; 1× fail: 1 rows written; none of 172 GET endpoints read differs
- **rl_rentcafe** passes: `arrival:resident_ledger_entries` (1 rows; GET /api/residents/leases/1 shows it: .balance: '0.0' -> '2465.0' (+1 more))
- **rl_unity** passes: `arrival:assets` (1 rows; GET /api/workspace/assets/12130 shows it: .child_count: '2' -> '3' (+1 more))
- **rl_unity** other results: 1× fail: 1 rows written; none of 27 GET endpoints read differs
- **rl_uber** other results: 5× fail: 1 rows written; none of 13 GET endpoints read differs; 1× no target: no candidate rows (even after the agent set one up via POST /api/rider; 1× no target: the clone's own clock already covers this time
- **rl_wexbenefits** other results: 1× no target: the clone's own clock already covers this time
- **rl_charlesschwab** passes: `arrival:investing_themes` (1 rows; GET /api/themes shows it: .items: 45 items -> 46 items); `arrival:legacy_companies_in_news` (1 rows; GET /api/research/legacy/ideas/stocks shows it: .companies_in_news: 10 items -> 11); `arrival:legacy_holding_headlines` (1 rows; GET /api/research/legacy/ideas/etfs shows it: .top_holdings.items: 10 items -> 11 ); `arrival:research_articles` (1 rows; GET /api/is.ResearchExperience/v1/news/headlines shows it: .news[0].date: '2026-11)
- **rl_charlesschwab** other results: 13× no target: the clone's own clock already covers this time; 1× fail: 1 rows written; none of 205 GET endpoints read differs; 1× fail: 1 rows written; none of 247 GET endpoints read differs; 1× fail: 1 rows written; none of 251 GET endpoints read differs
- **rl_booking_com** passes: `arrival:property_questions` (1 rows; GET /api/hotel/cz/prague-stay-10/questions shows it: .other: 4 items -> 5 items)
- **rl_booking_com** other results: 2× no target: the clone's own clock already covers this time; 2× fail: 1 rows written; none of 32 GET endpoints read differs
- **rl_fandango** passes: `arrival:articles` (1 rows; GET /api/news shows it: .articles[0].category: 'Trailers' -> 'Lists'); `arrival:movies` (1 rows; GET /api/movies shows it: .total: '234' -> '235'); `arrival:videos` (1 rows; GET /api/movies/california-schemin-2026-245477 shows it: .videos: 1 items -> 2 ite)
- **rl_fandango** other results: 4× fail: 1 rows written; none of 37 GET endpoints read differs; 3× no target: the clone's own clock already covers this time; 2× fail: 1 rows written; none of 31 GET endpoints read differs; 1× fail: 1 rows written; none of 38 GET endpoints read differs

Reading this table:
- **"no target: the clone's own clock already covers this time"**: an `expire` on a running clock. The stored end
  passes by itself, so the driver has nothing to do unless `--speed` > 1.
- **"none of N GET endpoints read differs"**: the row was written, but no API call reachable from it shows the
  change. This happens when the row belongs to another person, when an endpoint needs parameters the driver cannot
  fill, or when the value is computed in code. Such processes are disabled until `overrides` say otherwise.
- **Category guesses:** Unity's (`mobility`) is wrong and Booking.com's has no clear winner (`generic`). Set
  `pack:` in `clones.yaml`; it wins over the guess.
- **Agent identity:** Booking.com's identity is GraphQL-only and Unity has no users table, so their agent is `none`.
  Processes that need the agent (ownership, talk) are skipped there.

## Decisions

- Every clone runs from a disposable copy, never its repo: `./run.sh --dev` rewrites `backend/data/data.db`
  (triggers, cleared change log) and creates `.venv`/`node_modules` inside the repo.
- Undo uses the clone's change log (full old/new rows + rowid), not `/api/state`: state restore wipes and reloads
  every table, and Zocdoc's export is 58 MB. `revert(purge=True)` also removes the change-log rows of both the
  original change and the undo, so the log ends exactly where it started.
- "Owned by the agent" is decided per row (a table is the agent's own only if every owner value is the agent).
  Agent alias rows (Slack `members`) count as the agent. Other people change the agent's rows only through a linked
  counterparty (a provider cancels the agent's appointment).
- When no other person rows exist (Zocdoc has one patient), other people exist only as labels
  (`world:patient-<n>`).
- Status values come from the DB plus literals the backend writes near that table's model. The change log is
  cleared at every clone start, so it rarely has history.
- Events fire at their *scheduled* virtual time; activity curves thin the Poisson streams; an awake person is
  preferred as the actor.
- live.js fires `online` + `focus` + `visibilitychange`. SWR skips focus revalidation while it thinks it is offline,
  which a background tab can cause; `online` also triggers reconnect re-fetches.
- Readiness evidence = an endpoint whose answer changes with the event (setup kept, the process's own writes undone),
  is stable on its own, and has timestamps near now masked. A missing target is set up as the agent would
  (learned template) or fired at its due time.
- Tables with BLOB columns are skipped: change logs store BLOBs as length/hex (or not at all), so writes could not be
  undone, and `/api/sql` cannot return bytes.
- An arrival copies the side-effect rows written with its sibling (within 5 s). A child table stops arriving on its
  own only when most of its rows are such side effects.
- Running-clock clones: an episode starts at the clone's now. For byte-identical reruns pass `--start`.

## Template requests (what would make every clone easier to drive)

1. **Slack: install the change-log triggers at start**, like the other clones' `sync_state_and_triggers.py`.
2. **Keep change-log history across restarts** (every clone runs `DELETE FROM dbchangelog` at start), so lifecycle
   transitions can be learned from data.
3. **`/api/sql`: bind parameters and a list of statements in one transaction.** Today it is one statement, and a
   `:word` inside a literal is read as a bind. Multi-row world events are not atomic, though every partial write is
   undone.
4. **Per-user API identity** (Slack's programmatic API resolves every token to the default user), so other actors
   could act through the API instead of learned SQL bundles.
5. **Built-in live updates:** a cheap version endpoint plus focus or interval re-fetch. Slack turns focus re-fetch
   off, so the proxy has to reload pages.
6. **A standard identity endpoint** (`GET /api/me`). Today: `/api/patient/me`, `/api/auth/me`, `/api/users/me`,
   GraphQL.
7. **Log BLOB columns as hex** in the change log (Schwab's triggers do not handle BLOBs at all).
8. **No writes on GET** (Uber ride phases, Schwab account snapshots, Unity play sessions, Booking.com
   photos/flights/telemetry): such writes are stamped as the agent's own.
9. **Seed consistency:** Zocdoc stores both `canceled` and `cancelled`. Booking.com's browser clock is frozen at
   2026-07-01 while its backend runs on real time.
10. **Slack: fix reaction keys** (`patches/rl_slack-reaction-keys.patch`).
11. **Slack:** ship the seed DB (or the `real_data.json` its deterministic seeder needs); the configured persona
    exists only in the Drive DB.

## Not done / limits

- The M8 clones were checked through the API only (backend-only sandboxes), not on screen.
- Values computed in code cannot change by writing data (Booking.com prices, Uber Eats stages from `time.time()`,
  nearby cars from unseeded `random`); those are reported, not worked around.
- `expire` on running-clock clones only has targets with `--speed` > 1.
