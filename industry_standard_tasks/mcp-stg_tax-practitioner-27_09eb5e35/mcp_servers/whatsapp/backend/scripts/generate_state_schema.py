#!/usr/bin/env python3

"""Generate schema.json describing the /state payload structure."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DB_PATH = BACKEND_ROOT / "data" / "data.db"
DEFAULT_SCHEMA_PATH = BACKEND_ROOT / "data" / "state_schema.json"


def resolve_db_path(path_str: Optional[str]) -> Path:
    if path_str:
        candidate = Path(path_str).expanduser().resolve()
        if candidate.exists():
            return candidate
        raise FileNotFoundError(f"Database file not found: {candidate}")

    if DEFAULT_DB_PATH.exists():
        return DEFAULT_DB_PATH

    env_db = os.getenv("DATABASE_URL")
    if env_db and env_db.startswith("sqlite"):
        db_file = env_db.split("///")[-1].split("?")[0]
        candidate = Path(db_file)
        if candidate.exists():
            return candidate

    raise FileNotFoundError("Could not locate database file. Pass --db PATH")


def get_tables(conn: sqlite3.Connection) -> List[str]:
    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    return [row[0] for row in cursor.fetchall()]


def get_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    cursor = conn.execute(f"PRAGMA table_info('{table_name}')")
    return [row[1] for row in cursor.fetchall()]


def build_schema(conn: sqlite3.Connection) -> Dict[str, Dict[str, List[str]]]:
    schema: Dict[str, Dict[str, List[str]]] = {"state": {}}
    for table in get_tables(conn):
        schema["state"][table] = get_columns(conn, table)
    return schema


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate schema.json for /state payload")
    parser.add_argument("--db", dest="db_path", help="Path to SQLite database file")
    parser.add_argument(
        "--output",
        dest="output_path",
        help="Where to write schema.json",
        default=str(DEFAULT_SCHEMA_PATH),
    )
    parser.add_argument("--quiet", action="store_true", help="Do not print schema path")
    args = parser.parse_args()

    db_path = resolve_db_path(args.db_path)
    output_path = Path(args.output_path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        schema = build_schema(conn)
    finally:
        conn.close()

    output_path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not args.quiet:
        print(f"Schema written to {output_path}")


if __name__ == "__main__":
    main()
