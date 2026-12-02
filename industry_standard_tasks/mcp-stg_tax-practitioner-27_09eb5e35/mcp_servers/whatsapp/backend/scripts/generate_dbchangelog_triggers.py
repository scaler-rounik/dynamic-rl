#!/usr/bin/env python3
"""
Generate dbchangelog triggers with full row capture for all tracked tables.

This script generates SQL triggers that capture full row data (old_values and new_values)
for changelog tracking. The triggers are created after seed insertion to avoid
capturing changelog entries during seeding.

Usage:
    python scripts/generate_dbchangelog_triggers.py
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path


def get_table_columns_from_schema(schema_path: Path) -> dict[str, list[str]]:
    """Get table columns from state_schema.json."""
    with open(schema_path, "r") as f:
        schema = json.load(f)
    return schema.get("state", {})


def get_id_column(table_name: str, columns: list[str]) -> list[str]:
    """Get the primary identifier column(s) for a table."""
    # Tables with composite primary keys. Without this, the change_id is built
    # from only the first PK column, so multiple rows sharing it in one insert
    # (e.g. several products added to the same collection) collide on change_id.
    composite_keys = {
        "collection_products": ["collection_id", "product_id"],
        "chat_labels": ["chat_id", "label_id"],
        "broadcast_list_members": ["broadcast_list_id", "chat_id"],
        "broadcast_list_labels": ["broadcast_list_id", "label_id"],
        "message_contacts": ["message_id", "idx"],
    }
    
    if table_name in composite_keys:
        return composite_keys[table_name]
    elif "id" in columns:
        return ["id"]
    else:
        return [columns[0]] if columns else ["id"]


def generate_json_object(prefix: str, columns: list[str]) -> str:
    """Generate a json_object call for the given columns."""
    pairs = []
    for col in columns:
        pairs.append(f"'{col}', {prefix}.{col}")
    return "json_object(\n        " + ",\n        ".join(pairs) + "\n      )"


def generate_trigger_sql(table_name: str, columns: list[str], operation: str) -> str:
    """Generate SQL trigger with full row capture."""
    id_cols = get_id_column(table_name, columns)
    trigger_suffix = {"INSERT": "ai", "UPDATE": "au", "DELETE": "ad"}[operation]
    trigger_name = f"{table_name}_{trigger_suffix}"
    
    # Build the ID expression
    if len(id_cols) > 1:
        new_id_expr = " || '_' || ".join([f"new.{col}" for col in id_cols])
        old_id_expr = " || '_' || ".join([f"old.{col}" for col in id_cols])
    else:
        new_id_expr = f"new.{id_cols[0]}"
        old_id_expr = f"old.{id_cols[0]}"
    
    primary_id = id_cols[0]  # For description, use first column
    
    if operation == "INSERT":
        description = f"'INSERT on {table_name}' || COALESCE(': ' || new.{primary_id}, '')"
        change_id = f"'{table_name}_insert_' || {new_id_expr} || '_' || strftime('%s%f', 'now')"
        details = f"""json_object(
      'operation', 'INSERT',
      'table', '{table_name}',
      'rowid', new.rowid,
      'new_values', {generate_json_object('new', columns)}
    )"""
    elif operation == "UPDATE":
        description = f"'UPDATE on {table_name}' || COALESCE(': ' || old.{primary_id} || ' -> ' || new.{primary_id}, '')"
        change_id = f"'{table_name}_update_' || {new_id_expr} || '_' || strftime('%s%f', 'now')"
        details = f"""json_object(
      'operation', 'UPDATE',
      'table', '{table_name}',
      'rowid', new.rowid,
      'old_values', {generate_json_object('old', columns)},
      'new_values', {generate_json_object('new', columns)}
    )"""
    else:  # DELETE
        description = f"'DELETE on {table_name}' || COALESCE(': ' || old.{primary_id}, '')"
        change_id = f"'{table_name}_delete_' || {old_id_expr} || '_' || strftime('%s%f', 'now')"
        details = f"""json_object(
      'operation', 'DELETE',
      'table', '{table_name}',
      'rowid', old.rowid,
      'old_values', {generate_json_object('old', columns)}
    )"""

    timing = "AFTER " + operation
    
    return f"""
-- {operation} Trigger for {table_name}
DROP TRIGGER IF EXISTS {trigger_name};
CREATE TRIGGER {trigger_name} {timing} ON {table_name}
FOR EACH ROW
BEGIN
  INSERT INTO dbchangelog(
    change_id,
    author,
    date_executed,
    order_executed,
    description,
    tag,
    details,
    created_at,
    updated_at
  )
  VALUES (
    {change_id},
    'System Trigger',
    datetime('now'),
    (SELECT COALESCE(MAX(order_executed), 0) + 1 FROM dbchangelog),
    {description},
    'audit',
    {details},
    datetime('now'),
    datetime('now')
  );
END;
"""


def create_triggers_for_all_tables(db_path: Path, schema_path: Path, verbose: bool = True) -> None:
    """Create triggers for all tracked tables.
    
    Tables are read from state_schema.json. System tables like dbchangelog,
    alembic_version, etc. are automatically excluded.
    
    Columns are read from state_schema.json only, not from the database.
    """
    # System/internal tables to exclude from changelog tracking
    excluded_tables = {
        'dbchangelog',  # Don't track changes to the changelog itself
        'alembic_version',  # Alembic migration tracking table
    }
    
    # Get table schemas from state_schema.json
    table_schemas = get_table_columns_from_schema(schema_path)
    
    # Get all tables from schema, excluding system tables
    tracked_tables = [
        table_name for table_name in table_schemas.keys()
        if table_name not in excluded_tables
    ]
    
    if not tracked_tables:
        if verbose:
            print("  WARNING: No tables found in schema to track")
        return

    conn = sqlite3.connect(str(db_path))
    try:
        for table_name in tracked_tables:
            columns = table_schemas[table_name]

            if not columns:
                if verbose:
                    print(f"  WARNING: Table {table_name} has no columns in schema, skipping")
                continue

            for operation in ["INSERT", "UPDATE", "DELETE"]:
                trigger_sql = generate_trigger_sql(table_name, columns, operation)
                try:
                    conn.executescript(trigger_sql)
                except Exception as e:
                    if verbose:
                        print(f"  ERROR creating {operation} trigger for {table_name}: {e}")
                    raise

        conn.commit()
    finally:
        conn.close()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Generate dbchangelog triggers from state_schema.json")
    parser.add_argument("--quiet", action="store_true", help="Minimal output (single line only)")
    args = parser.parse_args()
    quiet = args.quiet

    script_dir = Path(__file__).parent
    backend_dir = script_dir.parent
    db_path = backend_dir / "data" / "data.db"
    schema_path = backend_dir / "data" / "state_schema.json"

    if not db_path.exists():
        print(f"ERROR: Database not found at {db_path}", file=sys.stderr)
        print("Please run migrations first to create the database.", file=sys.stderr)
        return 1

    if not schema_path.exists():
        print(f"ERROR: Schema file not found at {schema_path}", file=sys.stderr)
        print("Please run scripts/generate_state_schema.py first.", file=sys.stderr)
        return 1

    if not quiet:
        print("Adding triggers")
    create_triggers_for_all_tables(db_path, schema_path, verbose=not quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
