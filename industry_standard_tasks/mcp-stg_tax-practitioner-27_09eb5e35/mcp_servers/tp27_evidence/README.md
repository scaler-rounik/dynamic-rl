# Tax Practitioner evidence tools (grader only)

This server is in `grader_mcp_servers`, never `enabled_mcp_servers`. It supplies
`database_schema`, `query_database`, `list_deliverables`, and `inspect_deliverable`.
Initial queries restore and verify exact original compressed seeds into a private
grader cache; final queries use the live SQLite DB read-only. Binary fields are base64.
Use SQL substr() / LIMIT / OFFSET for large values. DOCX and XLSX hand-ins are parsed
by the original source benchmark parser, preserving its text/paragraphs and
sheet_order/sheets/formula representations. Semantic scoring remains rubric-based.

The config declares `APP_FS_ROOT`, `STATE_LOCATION`, `MCP_PORT`, and `MCP_TRANSPORT`.
The evidence server additionally reads `APP_STATES_ROOT`, the parent of the eight
app state directories. All are configurable; HTTP is served at `/mcp`.
Run setup, populate, command/args and snapshot_hook from the registration JSON from
this project root. Setup/populate are idempotent and use Python 3.13 / public PyPI.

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

- `database_schema`
- `query_database`
- `list_deliverables`
- `inspect_deliverable`
