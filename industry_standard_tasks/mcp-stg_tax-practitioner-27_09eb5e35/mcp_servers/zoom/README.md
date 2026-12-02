# zoom STG server

The original application MCP tools talk only to the original local FastAPI backend.
Both source trees are delivered. No ECR pull or private service is needed at runtime.
The `tasks` tool profile is preserved; tool names, schemas and docstrings are in
`src/`. Transport is HTTP at `/mcp`; stdio is also accepted by the wrapper.

Run the four lifecycle commands from `zoom.json` from this project root. Setup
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

- `get_meeting_assets`
- `get_recording_resource`
- `recordings_list`
- `search_meetings`
- `search_zoom`
- `check_backend_status`
- `list_meetings`
- `get_meeting`
- `list_trashed_meetings`
- `list_meeting_templates`
- `search_users`
- `list_field_options`
- `schedule_meeting`
- `update_meeting`
- `delete_meeting`
- `join_meeting`
- `list_meeting_participants`
- `list_chat_messages`
- `send_chat_message`
- `get_host_tools`
- `get_breakout_session`
- `list_surveys`
- `get_survey`
- `list_meeting_polls`
- `get_meeting_survey`
- `list_recordings`
- `get_recording`
- `get_recording_transcript`
- `list_transcripts`
- `get_transcript`
- `download_recording_video`
- `list_summaries`
- `get_summary`
- `edit_summary_section`
- `get_my_profile`
