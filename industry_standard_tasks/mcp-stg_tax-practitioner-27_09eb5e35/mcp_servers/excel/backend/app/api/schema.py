"""Schema API.

Endpoint to return the database schema (tables, columns, types) without any row data.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from sqlalchemy import inspect, text

from app.db.session import engine

router = APIRouter(prefix="/schema", tags=["Schema"], include_in_schema=True)


@router.get(
    "",
    summary="Get database schema",
    description="Returns the complete database schema with table and column information. No row data is included.",
)
async def get_schema() -> dict[str, Any]:
    """Return the database schema (tables, columns, types) without any row data."""
    schema: dict[str, Any] = {}

    with engine.connect() as conn:
        # Get all table names
        result = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        )
        table_names: list[str] = [row[0] for row in result.fetchall()]

        inspector = inspect(engine)
        for table_name in table_names:
            columns: list[dict[str, Any]] = []
            for col in inspector.get_columns(table_name):
                columns.append({
                    "name": col["name"],
                    "type": str(col["type"]),
                    "nullable": col.get("nullable", True),
                    "default": str(col["default"]) if col.get("default") is not None else None,
                    "primary_key": col.get("primary_key", 0) == 1 if isinstance(col.get("primary_key"), int) else bool(col.get("primary_key", False)),
                })

            # Get primary keys
            pk = inspector.get_pk_constraint(table_name)
            primary_keys: list[str] = pk.get("constrained_columns", []) if pk else []

            # Get foreign keys
            foreign_keys: list[dict[str, Any]] = []
            for fk in inspector.get_foreign_keys(table_name):
                foreign_keys.append({
                    "constrained_columns": fk.get("constrained_columns", []),
                    "referred_table": fk.get("referred_table", ""),
                    "referred_columns": fk.get("referred_columns", []),
                })

            schema[table_name] = {
                "columns": columns,
                "primary_keys": primary_keys,
                "foreign_keys": foreign_keys,
            }

    return {"schema": schema}
