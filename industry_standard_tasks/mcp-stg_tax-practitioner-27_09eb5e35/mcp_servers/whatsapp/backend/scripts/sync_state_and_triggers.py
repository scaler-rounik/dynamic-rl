#!/usr/bin/env python3
"""
Reusable utility: drop dbchangelog triggers, clear dbchangelog table, update
state_schema.json from the database, then recreate triggers.

Use at all entrypoints (dev run, Docker start, backend-only container) so that
triggers stay in sync with the current DB and state_schema.

Flow:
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
