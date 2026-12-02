# excel STG server

The original application MCP tools talk only to the original local FastAPI backend.
Both source trees are delivered. No ECR pull or private service is needed at runtime.
The `tasks` tool profile is preserved; tool names, schemas and docstrings are in
`src/`. Transport is HTTP at `/mcp`; stdio is also accepted by the wrapper.

Run the four lifecycle commands from `excel.json` from this project root. Setup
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
- `list_workbooks`
- `get_workbook`
- `list_users`
- `list_folders`
- `move_workbook_to_folder`
- `create_workbook`
- `rename_workbook`
- `delete_workbook`
- `duplicate_workbook`
- `list_sheets`
- `get_sheet`
- `create_sheet`
- `rename_sheet`
- `delete_sheet`
- `duplicate_sheet`
- `hide_sheet`
- `unhide_sheet`
- `move_sheet`
- `freeze_panes`
- `freeze_top_row`
- `freeze_first_column`
- `unfreeze_panes`
- `read_cells`
- `find_cells`
- `set_cell_value`
- `set_cell_formula`
- `set_cell_values`
- `clear_cells`
- `format_cells`
- `set_row_height`
- `set_column_width`
- `hide_rows`
- `unhide_rows`
- `insert_rows`
- `insert_columns`
- `list_comments`
- `create_comment`
- `resolve_comment`
- `unresolve_comment`
- `list_notes`
- `set_note`
- `delete_note`
- `list_conditional_formatting_rules`
- `list_named_ranges`
- `list_shares`
- `list_share_links`
- `share_workbook`
- `update_share_permission`
- `revoke_share`
- `create_share_link`
- `delete_share_link`
- `list_versions`
- `restore_version`
- `list_sheet_objects`
- `list_styles`
- `create_table`
- `rename_table`
- `apply_table_style`
- `set_table_style_options`
- `resize_table`
- `convert_table_to_range`
- `delete_table`
- `remove_duplicates`
- `set_filter`
- `filter_column`
- `clear_filters`
- `read_pivot_table`
- `create_pivot_table`
- `update_pivot_table_fields`
- `delete_pivot_table`
- `rename_pivot_table`
- `move_pivot_table`
- `set_pivot_table_style`
- `filter_pivot_table`
- `sort_pivot_table`
- `insert_shape`
- `set_shape_text`
- `insert_slicer`
- `set_slicer_selection`
- `delete_slicer`
- `update_slicer`
- `insert_chart`
- `update_chart`
- `delete_chart`
- `duplicate_chart`
- `move_chart_to_sheet`
- `set_data_validation`
- `clear_data_validation`
- `check_cell_input`
