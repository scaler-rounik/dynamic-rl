#!/usr/bin/env python3
"""
Reusable utility: materialize the MCP scaffold tables, drop dbchangelog triggers,
clear the dbchangelog table, update state_schema.json from the database, then
recreate triggers.

Use at all entrypoints (dev run, Docker start, backend-only container) so that
triggers stay in sync with the current DB and state_schema.

Flow:
  0. Create + seed the MCP surface's `mcp_`-prefixed scaffold tables
  1. Drop existing dbchangelog triggers (names ending _ai, _au, _ad)
  2. Clear the dbchangelog table
  3. Generate/update state_schema.json from data.db (generate_state_schema.py)
  4. Re-add triggers from state_schema (generate_dbchangelog_triggers.py)

Usage:
  From backend directory:
    uv run python scripts/sync_state_and_triggers.py
  Or with system Python:
    python scripts/sync_state_and_triggers.py
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path


def _table_names(db_path: Path) -> set[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        conn.close()


def ensure_mcp_scaffold_tables(backend_dir: Path, db_path: Path) -> int:
    """Materialize the MCP surface's ``mcp_``-prefixed tables before the schema is read.

    Those tables are created by ``mcp/server.py`` at startup, and every entrypoint
    starts the server *after* running this sync. So ``state_schema.json`` never
    described them, while ``GET /api/v2/state`` — a live ``SELECT *`` over whatever
    tables exist — always exported them. The snapshot could not be POSTed back:
    the restore validator rejected its own output with "unexpected tables:
    ['mcp_attachables', 'mcp_budgets', ...]". Creating them here closes that window
    and puts them under the dbchangelog triggers generated in step 4.

    Returns 0 on success, 1 if the surface is present but its tables could not be
    materialized. A repo with no ``mcp/`` directory (backend-only container) has no
    scaffold tables to create and no inconsistency to fix, so it is not an error.
    """
    mcp_dir = backend_dir.parent / "mcp"
    if not mcp_dir.is_dir():
        return 0

    for path in (mcp_dir, backend_dir):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))

    try:
        import tools as mcp_tools
        from tools.impl.handlers.scaffolded import ENTITY_SPECS
    except Exception as exc:
        print(
            f"sync_state_and_triggers: MCP surface at {mcp_dir} is not importable "
            f"({exc}); state_schema would omit its tables and /state could not "
            "round-trip",
            file=sys.stderr,
        )
        return 1

    # Swallows its own errors so it can never block serving; the check below is what
    # turns a failure here into a visible one.
    mcp_tools.ensure_backing_tables()

    missing = sorted(
        {spec["table"] for spec in ENTITY_SPECS.values()} - _table_names(db_path)
    )
    if missing:
        print(
            f"sync_state_and_triggers: MCP scaffold tables missing from {db_path} "
            f"after ensure_backing_tables(): {missing}",
            file=sys.stderr,
        )
        return 1
    return 0


def drop_triggers_and_clear_dbchangelog(db_path: Path, verbose: bool = True) -> None:
    """Drop all dbchangelog triggers (_ai, _au, _ad) and clear the dbchangelog table."""
    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'trigger'
              AND (name LIKE '%_ai' OR name LIKE '%_au' OR name LIKE '%_ad')
            ORDER BY name
            """
        )
        trigger_names = [row[0] for row in cursor.fetchall()]

        for name in trigger_names:
            conn.execute(f"DROP TRIGGER IF EXISTS {name}")

        conn.execute("DELETE FROM dbchangelog")
        conn.commit()
    finally:
        conn.close()


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    backend_dir = script_dir.parent

    db_path = backend_dir / "data" / "data.db"
    if not db_path.exists():
        print(
            f"Database not found at {db_path}; skipping state/trigger sync.",
            file=sys.stderr,
        )
        return 0

    # Step 0: Materialize the MCP scaffold tables so the schema below describes them
    print("Ensuring MCP scaffold tables")
    rc = ensure_mcp_scaffold_tables(backend_dir, db_path)
    if rc != 0:
        return rc

    # Step 1: Drop triggers and clear dbchangelog
    print("Dropping triggers")
    try:
        drop_triggers_and_clear_dbchangelog(db_path, verbose=False)
    except sqlite3.OperationalError as e:
        if "no such table: dbchangelog" in str(e).lower():
            pass
        else:
            print(f"sync_state_and_triggers: drop/clear failed: {e}", file=sys.stderr)
            return 1

    # Step 2 & 3: Generate state_schema then re-add triggers
    steps = [
        ("generate_state_schema", script_dir / "generate_state_schema.py", ["--quiet"]),
        ("generate_dbchangelog_triggers", script_dir / "generate_dbchangelog_triggers.py", ["--quiet"]),
    ]

    for name, script, extra_args in steps:
        if not script.exists():
            print(f"Script not found: {script}", file=sys.stderr)
            return 1
        cmd = [sys.executable, str(script), *extra_args]
        if name == "generate_dbchangelog_triggers":
            print("Adding triggers")
        result = subprocess.run(cmd, cwd=str(backend_dir))
        if result.returncode != 0:
            print(f"sync_state_and_triggers: {name} failed with exit code {result.returncode}", file=sys.stderr)
            return result.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
