# M0 survey (read-only), 2026-12-01

Everything here was read from the clone repos with read-only git (`--no-optional-locks`) and
`sqlite3 'file:…?immutable=1'`, plus probes of a Zocdoc sandbox (a `git clone --local --no-hardlinks` copy in
`.sandboxes/`, never the repo). Baselines: `.baselines/<repo>.json`, checked with `wd baseline verify`.

## Baselines

12 git repos under `dynamic-rl/`: the 10 clones in the brief, plus `rl_fandango_dynamic` (the old
dynamics-engine work, to be ignored) and `rl_signal` (a new clone, not in the brief). All are on `main`
and clean, except:
- `rl_uber`: 2 pre-existing changes (`frontend/next-env.d.ts`, `pnpm-lock.yaml`);
- `rl_fandango_dynamic`: on `feat/dynamics-engine` with 53 changed/untracked paths.

Both are recorded as they are.

## The brief's facts, checked

| Brief says | Verified? | What the code says |
|---|---|---|
| `backend/app/api/sql.py` POST SQL endpoint | ✔ all 10 | `POST /api/sql`, body `{"sql": "..."}` → `{success, data, rows_affected, error}`. **One statement per call** (`You can only execute one statement at a time`). **No parameters**; the text goes through SQLAlchemy `text()`, so a `:word` even inside a string literal is read as a bind and fails. Escaping it as `\:` works (verified live). Errors come back as HTTP 200 with `success:false`. It commits after a SELECT too. Unity's version needs a non-empty `sql`. |
| SQL auth | ✔ | Basic auth is off by default in all 10 `config.yaml`s. When on, `/api/sql`, `/api/dbchangelog`, `/api/grade`, `/api/seed` and the docs are protected. The failure code differs: 401 (Bill, Booking.com, Schwab, Unity, Slack) or 404 (Fandango, RentCafe, Uber, WEX). Schwab doesn't protect `/api/state`. |
| `dbchangelog` + triggers on every table, `old_values`/`new_values`, `author` default `'System Trigger'`, `change_id` `<table>_<op>_<id>_<wall-clock>` | ✔ with caveats | `details` = `json_object(operation, table, rowid, old_values, new_values)`. The `rowid` makes undo exact. Triggers cover the tables in `backend/data/state_schema.json` except `dbchangelog`/`alembic_version`. Caveats below. |
| Change log is a usable history | ✘ | `scripts/sync_state_and_triggers.py` **drops all triggers and runs `DELETE FROM dbchangelog` at every start** (dev, Docker, `backend/run.sh`). The change log is empty when a clone starts, so lifecycle transitions can't be learned from it on a fresh clone. I also learn them from code: string values assigned to the status column. |
| `change_id` shape | ✔ mostly | Bill, RentCafe and Unity append a random hex suffix. The wall clock is `strftime('%s%f','now')`, and `date_executed`/`created_at` use SQLite `datetime('now')`: real time, never the app clock. |
| BLOBs | differs | Bill and WEX log BLOBs as their length, and RentCafe as hex. Schwab has `LargeBinary` columns with no handling, so writes to those tables fail while triggers are on. |
| State export/restore (`/api/state`, `/api/v2/state`) | ✔ | Export covers every table, `dbchangelog` included. Bill and Uber leave out `_hub_events`. Restore wipes and reloads **every** table and rejects a payload whose table set differs. Zocdoc's export is 58 MB. **The driver uses the change log for undo, not state restore.** |
| `/api/schema`, `openapi.json` | ✔ | `/api/openapi.json` and `/api/schema` (hidden from OpenAPI). nginx (port 80): `/api/` goes to backend :8000, `/` to frontend :3000. In dev, the Next rewrite sends `/api/:path*` to `$NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api`), so one web URL serves pages and API. |
| Env overrides | ✔ | `RL_ENV_` prefix (or plain names): `BASIC_AUTH_ENABLED`, `AUTH_KEY`, `CURRENT_USER_ID`, `CURRENT_DATE`, `DATABASE_PATH`, `APP_URL`, plus `RL_ENV_CLOCK_FILE` / `RL_ENV_CLOCK_STARTED_AT` in running-clock clones. `config.schema.json` has `additionalProperties: false`. Fandango: config beats env for the anchor. |
| Table-valued pragmas | ✔ | `pragma_table_info`, `pragma_foreign_key_list` and `pragma_foreign_key_check` work through `/api/sql` (live on Zocdoc). |
| FEATURES.md on main only in Slack (`grader/FEATURES.md`); elsewhere on `atomic-feature-tasks/*` at `grader/features/FEATURES.md` | ✔ | As stated. Booking.com has two complementary atomic branches (guest and partner features). |
| Compose bind mounts | none | No `docker-compose` file mounts a repo path. Fandango/RentCafe's prod `run.sh` mounts `config.yaml` read-only. **But `./run.sh --dev` runs in the repo itself**: it rewrites `backend/data/data.db` (triggers, cleared log), creates `.venv`/`node_modules`, and writes `/tmp/rl-env-clock-started-at`. **So every clone runs from a sandbox** (`scripts/sandbox.sh`), with its own clock file. |

## Grader tasks (for the protected set)

On `atomic-feature-tasks/*` branches, each task is `grader/staging/<uuid>/{task.json, grader.py, auxiliary_data.json, __init__.py}`.
- `task.json` keys: `simplified_instructions`, `instructions`, `starting_url`, `task_core_feature`, …
- `grader.py` names its tables (`_rows(state, "booking_drafts")`) and its rows (`TARGET_PROVIDER_ID = 3523`, literal before-values).

Slack's atomic branch also has `grader/tasks/`, `grader/correct_tasks/` and `grader/mcp/`, about 3,100 `task.json` files in all. `main` has no tasks in any clone.

## Per-clone summary

| clone | data.db in repo | clock (backend / browser) | fetching, focus refetch → `refresh` | agent identity | other actors in DB | tasks (atomic) | sandbox ports (api/web) |
|---|---|---|---|---|---|---|---|
| rl_zocdoc | **tracked**, 45 MB | frozen 2026-07-23T00:00Z / frozen | SWR, default focus revalidation → `focus` | `GET /api/patient/me` (`patient_users`, config `external_id`) | **none** (1 patient) | 24 | 8101/3101 |
| rl_slack | **absent** (Google Drive download, see below) | running from anchor; anchor `""` = real time | React Query, `refetchOnWindowFocus: false` + `staleTime` 60 s → `reload` | `GET /api/auth/me`, `users.id = UI1KYHGVEVM` | many members (in the downloaded DB) | ~3,100 | 8102/3102 |
| rl_bill | tracked, 14 MB | running / running, real time | SWR, focus on; some polls | `GET /api/users/me` | 8 other users | 386 | 8103/3103 |
| rl_booking_com | absent (seed in sandbox) | `utcnow` frozen if set, else real / **browser frozen at 2026-07-01** | SWR, many focus-off hooks | `POST /api/dml/graphql` | partner users | 30 + 72 | 8104/3104 |
| rl_charlesschwab | absent (seed in sandbox) | `utcnow` frozen / frozen | SWR; quote bar 5 s poll | `GET /api/is.myProfileExpWeb/V1/MyProfile` (`clients`) | 1 client | 2,444 | 8105/3105 |
| rl_fandango | absent (seed in sandbox) | running from 2026-10-08T16:00Z / running | SWR, focus on (catalog keys off) | `GET /api/users/me` | 9 users | 90 + 44 | 8106/3106 |
| rl_rentcafe | tracked, 36 MB | `utcnow` frozen / frozen | SWR, focus on | `GET /api/users/me` (`renter_profiles`) | none | 107 + 206 | 8107/3107 |
| rl_uber | gitignored but present, 232 MB + WAL (copy into the sandbox) | running / running | SWR; 4 s / 20 s polls; many focus-off | `POST /api/graphql` `CurrentUserRidersWeb` | none (1 user) | 103 | 8108/3108 |
| rl_unity | tracked, 51 MB | `utcnow` frozen / frozen (env only) | SWR; CATALOG keys focus-off | none (no users table) | n/a | 230 | 8109/3109 |
| rl_wexbenefits | absent (seed in sandbox) | `utcnow` frozen / frozen | SWR; some focus-off | `GET /api/portal/session` (`members`) | 1 member | 108 + 81 | 8110/3110 |

"Seed in sandbox" means running the repo's own seed script inside the disposable copy. It never calls a clone's seed endpoint.

## Things the driver cannot change by writing data (report, don't work around)

- **Values computed in code:**
  - Booking.com prices (`services/inventory_pricing.py`)
  - Uber's Eats order stage (`time.time()`) and nearby cars (unseeded `random`)
  - Schwab `bonds.py` `datetime.now(ET)`
- **Write-on-read**, where a GET commits and so would be stamped as the agent's change:
  - Uber ride phases (`trip_service.py:489`)
  - Schwab account snapshots (`account_value_closes.py:70`)
  - Unity: `end_stale_play_sessions` before every request, and several GETs
  - Booking.com: photos, flights and telemetry GETs
  - Bill: accounting preferences
- **Background writers already in the clone:**
  - Slack `scheduled_delivery` thread: posts due scheduled messages; its writes carry the trigger author.
  - Bill/Booking hub threads: only run when a hub URL is set.

## rl_zocdoc in detail (verified live on the sandbox)

- 38 tracked tables, 114 triggers. `appointment_slots` has 309,798 rows, indexed on `provider_id` and `slot_date`.
- Other row counts: `appointments` 4, `notifications` 3, `provider_reviews` 17,121, `providers` 3,525. Only one `patient_users` row (id 1, `external_id` 2269f94b-…), so **"take" is a slot flag only**: there are no other patient rows to own appointments.
- Booking confirm (`booking.py:233`) creates an `upcoming` appointment, 3 tasks and an unread `Notification`, sets `is_booked`, and adds a care-team row. Drafts refuse an already-booked slot (`booking.py:143`).
- Appointment statuses in the seed: `canceled`, `cancelled` (both spellings), `completed`. Code adds `upcoming`. The seed has **no upcoming appointment**, so cancel/advance only have a target after the agent books one.
- Notifications: `GET /api/patient/notifications`, shown in the bell (`NotificationBell`, SWR key `/api/patient/notifications`). `created_at` is relative to the frozen clock.
- Patient-facing slots: `GET /api/patient/doctor/{slug}/slots` and `/availability` filter `is_booked = false`.

## rl_slack in detail

- **Single API user, confirmed:** `programmatic_api/auth.py:91` resolves any token to the default user ("Phase 1").
- **Focus refetch is off globally, confirmed:** `frontend/components/convex-client-provider.tsx`, `refetchOnWindowFocus: false`, `staleTime` 60 s.
- **Existing scheduler, confirmed:** `services/scheduled_delivery.py`, a daemon thread that posts due `scheduled_messages.postAt`.
- **Running clock:** anchor `""` = real time; clock-start file `RL_ENV_CLOCK_FILE` (default `/tmp/rl-env-clock-started-at`, shared, so sandboxes set their own).
- 55 tables in `state_schema.json`, including `messages`, `mentions`, `activity_notifications`, `channel_members`, `members`, `scheduled_messages` and `reactions`. There is also an FTS5 index with its own `messages_fts_*` triggers.
- **Different from the brief: no seed DB in the repo, and no offline way to build one.**
  - The README says to download `slack-db.zip` (~84 MB) from Google Drive.
  - `scripts/seed.py --real` needs a `transformation/real_data.json` that isn't in the repo.
  - The random seeder wouldn't create the configured persona `UI1KYHGVEVM`.
- **Also different: Slack never installs the change-log triggers itself.** There's no `sync_state_and_triggers.py`; only `state_service` re-creates triggers it finds during a restore. Whether the downloaded DB has them decides whether undo and labelling work. If it doesn't, Slack is reported as needing a template change.
