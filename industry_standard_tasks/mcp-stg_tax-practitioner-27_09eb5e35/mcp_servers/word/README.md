# word STG server

The original application MCP tools talk only to the original local FastAPI backend.
Both source trees are delivered. No ECR pull or private service is needed at runtime.
The `tasks` tool profile is preserved; tool names, schemas and docstrings are in
`src/`. Transport is HTTP at `/mcp`; stdio is also accepted by the wrapper.

Run the four lifecycle commands from `word.json` from this project root. Setup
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

- `get_document_text`
- `get_document_info`
- `get_document_outline`
- `list_available_documents`
- `add_heading`
- `add_paragraph`
- `add_table`
- `add_page_break`
- `delete_paragraph`
- `search_and_replace`
- `insert_header_near_text`
- `insert_numbered_list_near_text`
- `insert_line_or_paragraph_near_text`
- `replace_paragraph_block_below_header`
- `format_text`
- `format_table_cell_text`
- `format_all_occurrences`
- `get_paragraph_text`
- `find_text_in_document`
- `create_comment`
- `reply_to_comment`
- `get_all_comments`
- `get_comments_by_author`
- `get_comments_for_paragraph`
- `list_documents`
- `list_users`
- `get_document_structure`
- `get_paragraph_formatting`
- `get_table`
- `get_document_settings`
- `list_comments`
- `list_bookmarks`
- `list_stock_images`
- `list_editor_options`
- `list_document_versions`
- `get_document_version`
- `create_new_document`
- `rename_document`
- `duplicate_document`
- `delete_document`
- `apply_text_formatting`
- `set_paragraph_alignment`
- `set_paragraph_shading`
- `set_line_spacing`
- `set_paragraph_borders`
- `apply_text_style`
- `set_line_number_suppression`
- `convert_to_list`
- `set_checklist_item_checked`
- `set_table_style`
- `set_table_cell_shading`
- `insert_table_row`
- `insert_table_column`
- `delete_table_row`
- `delete_table_column`
- `insert_table`
- `insert_link`
- `insert_emoji`
- `insert_stock_image`
- `insert_bookmark`
- `insert_symbol`
- `insert_text`
- `add_list`
- `replace_text`
- `set_page_margins`
- `set_page_orientation`
- `set_page_size`
- `set_page_color`
- `set_page_border`
- `set_line_numbering`
- `add_comment_on_text`
- `edit_comment`
- `resolve_comment`
- `unresolve_comment`
- `delete_comment`
