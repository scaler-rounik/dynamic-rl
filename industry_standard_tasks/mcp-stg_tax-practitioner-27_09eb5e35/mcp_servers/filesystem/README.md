# Filesystem authoring tools

The source performer had a Python terminal for DOCX/XLSX/PDF creation. This server
preserves that capability in STG. `list_files`, `read_file`, `write_file`, `run_python`
and `view_image` work in `APP_FS_ROOT`; final hand-ins belong in `output/` there.
`run_python` has python-docx, openpyxl, pypdf and Pillow. In the default root-run STG
container it drops to the nobody account. App state directories are private to the
server processes. The STG container provides network isolation.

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

- `list_files`
- `read_file`
- `write_file`
- `run_python`
- `view_image`
