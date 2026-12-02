# outlook STG server

The original application MCP tools talk only to the original local FastAPI backend.
Both source trees are delivered. No ECR pull or private service is needed at runtime.
The `tasks` tool profile is preserved; tool names, schemas and docstrings are in
`src/`. Transport is HTTP at `/mcp`; stdio is also accepted by the wrapper.

Run the four lifecycle commands from `outlook.json` from this project root. Setup
uses Python 3.13 and public PyPI packages with upper bounds. The original git-only
greenlet dependency is replaced with the released public `greenlet>=3.1,<4`.
The original backend dependencies remain separate from the MCP dependencies.

`APP_FS_ROOT` is the shared workspace; finished deliverables go in its `output/`
directory. `STATE_LOCATION` owns the compressed seed, live SQLite DB, uploads and
snapshot. Populate restores the exact seeded DB only when no live DB exists; a
second populate preserves episode edits. Fresh attempts need fresh state roots.
Backend data/uploads helpers are redirected to that configured state directory.
`MCP_PORT` and `MCP_TRANSPORT` configure the MCP listener; `BACKEND_PORT` is its
loopback-only API port. Override the ports together when running multiple worlds.
`RL_ENV_CURRENT_DATE` keeps the source fixture date. `MCP_TOOL_PROFILE=tasks` is the
source catalog. `UV_PYTHON_DOWNLOADS` controls setup interpreter provisioning.

Populate verifies the seed's SHA-256. The snapshot hook checkpoints SQLite WAL,
records table counts and complete DB/upload file hashes, and leaves all original
state available to the grader-only `tp27_evidence` server. It does not generate a
semantic grade or change the task rubric. Harness authentication is random at
startup and is never included as an account credential in this delivery.

## Fixture layout and STG adaptation

Each app's `seed_manifest.json` identifies its lossless compression, ordered fixture
parts and original database checksum. Parts stay below STG's member-size limit.
Populate verifies the restored original DB. Where present, `assets.tar.zst` restores
and verifies every original upload payload; the original source record IDs remain
unchanged. The compressed source evidence index is grader-only and preserves the
original `records.id` values cited by rubrics.

The source backend's unused legacy grade route is omitted. Harness state, schema
and SQL routes require per-episode authentication. Business routes and the original
MCP task catalog are retained. Authentication is generated at startup, stored only
in private episode state, and is not an account key in this delivery.

## Validated tool catalog

- `check_backend_connection`
- `get_profile`
- `list_folders`
- `list_messages`
- `search_messages`
- `get_message`
- `get_conversation`
- `search_contacts`
- `list_recent_searches`
- `get_attachment`
- `send_email`
- `reply_to_message`
- `forward_message`
- `save_draft`
- `update_draft`
- `send_draft`
- `delete_draft`
- `mark_as_read`
- `mark_as_unread`
- `flag_message`
- `pin_message`
- `categorize_message`
- `remove_category_from_message`
- `snooze_message`
- `unsnooze_message`
- `move_message`
- `copy_message`
- `archive_message`
- `delete_message`
- `restore_message`
- `report_junk`
- `create_folder`
- `list_categories`
- `create_category`
- `list_signatures`
- `create_signature`
- `list_mail_rules`
- `create_mail_rule`
- `get_settings`
- `list_setting_options`
