"""State export/import helpers for the environment database."""

from __future__ import annotations

import json
import logging
import sys
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]

DB_PATH = str(settings.database_path)
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"
engine = create_async_engine(DATABASE_URL, echo=False, future=True)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

STATE_SCHEMA_PATH = BACKEND_ROOT / "data" / "state_schema.json"
try:
    STATE_SCHEMA = json.loads(STATE_SCHEMA_PATH.read_text(encoding="utf-8"))
except FileNotFoundError as exc:  # pragma: no cover - should exist after generate_state_schema
    raise RuntimeError(
        f"State schema file not found at {STATE_SCHEMA_PATH}. "
        "Run scripts/generate_state_schema.py to create it."
    ) from exc
except json.JSONDecodeError as exc:  # pragma: no cover - guard corrupted file
    raise RuntimeError(f"Unable to parse state schema JSON at {STATE_SCHEMA_PATH}") from exc

if "state" not in STATE_SCHEMA:  # pragma: no cover
    raise RuntimeError(
        f"State schema at {STATE_SCHEMA_PATH} is missing the 'state' key."
    )
EXPECTED_TABLES: Dict[str, List[str]] = STATE_SCHEMA["state"]


def _serialize_datetime(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _serialize_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return _serialize_datetime(value)
    if isinstance(value, bytes):
        return value.hex()
    if hasattr(value, "isoformat"):
        try:
            return _serialize_datetime(value)
        except Exception:  # pragma: no cover - best effort
            pass
    return str(value)


async def _get_all_tables(db_session: AsyncSession) -> List[str]:
    result = await db_session.execute(
        text(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_prisma%' "
            "ORDER BY name"
        )
    )
    rows = result.mappings().all()
    return [row["name"] for row in rows]


async def _get_table_columns(db_session: AsyncSession, table_name: str) -> List[str]:
    quoted_table_name = f'"{table_name}"'
    result = await db_session.execute(text(f"PRAGMA table_info({quoted_table_name})"))
    rows = result.mappings().all()
    return [row["name"] for row in rows]


async def _get_table_rows(db_session: AsyncSession, table_name: str) -> List[Dict[str, Any]]:
    quoted_table_name = f'"{table_name}"'
    result = await db_session.execute(text(f"SELECT * FROM {quoted_table_name}"))
    rows = result.mappings().all()
    serialized_rows: List[Dict[str, Any]] = []
    for row in rows:
        row_dict = dict(row)
        for key, value in row_dict.items():
            row_dict[key] = _serialize_value(value)
        serialized_rows.append(row_dict)
    return serialized_rows


def _validate_state_payload(state: Dict[str, Any]) -> None:
    expected_table_names: Set[str] = set(EXPECTED_TABLES.keys())
    received_table_names: Set[str] = set(state.keys())
    missing_tables = expected_table_names - received_table_names
    extra_tables = received_table_names - expected_table_names
    if missing_tables or extra_tables:
        detail_parts = []
        if missing_tables:
            detail_parts.append(f"missing tables: {sorted(missing_tables)}")
        if extra_tables:
            detail_parts.append(f"unexpected tables: {sorted(extra_tables)}")
        raise HTTPException(status_code=400, detail="Invalid state payload; " + ", ".join(detail_parts))

    for table_name, rows in state.items():
        if not isinstance(rows, list):
            raise HTTPException(
                status_code=400,
                detail=f"Table '{table_name}' must be an array of row objects",
            )
        expected_columns = set(EXPECTED_TABLES[table_name])
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {idx} in table '{table_name}' must be an object",
                )
            extra_columns = set(row.keys()) - expected_columns
            if extra_columns:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Row {idx} in table '{table_name}' contains unexpected columns: "
                        f"{sorted(extra_columns)}"
                    ),
                )


async def _clear_table(db_session: AsyncSession, table_name: str) -> None:
    quoted_table_name = f'"{table_name}"'
    await db_session.execute(text(f"DELETE FROM {quoted_table_name}"))


async def _insert_table_rows(
    db_session: AsyncSession,
    table_name: str,
    columns: List[str],
    rows: List[Dict[str, Any]],
    batch_size: int = 50_000,
) -> None:
    if not rows or not columns:
        return
    quoted_table_name = f'"{table_name}"'
    quoted_columns = [f'"{col}"' for col in columns]
    placeholders = ", ".join([f":{col}" for col in columns])
    columns_str = ", ".join(quoted_columns)
    insert_sql = f"INSERT INTO {quoted_table_name} ({columns_str}) VALUES ({placeholders})"

    total_rows = len(rows)
    for i in range(0, total_rows, batch_size):
        batch = rows[i : i + batch_size]
        batch_params = [{col: row.get(col) for col in columns} for row in batch]
        await db_session.execute(text(insert_sql), batch_params)
        if total_rows > 100_000 and i + batch_size < total_rows:
            logger.info("Inserted %s/%s rows into %s...", i + len(batch), total_rows, table_name)


async def get_database_schema(db_session: AsyncSession) -> List[Dict[str, Any]]:
    """Return column metadata for every table in the database."""

    schema: List[Dict[str, Any]] = []
    tables = await _get_all_tables(db_session)

    for table_name in tables:
        quoted_table_name = f'"{table_name}"'
        result = await db_session.execute(text(f"PRAGMA table_info({quoted_table_name})"))
        rows = result.mappings().all()

        columns = []
        for row in rows:
            columns.append(
                {
                    "name": row["name"],
                    "type": row["type"],
                    "nullable": row["notnull"] == 0,
                    "defaultValue": row["dflt_value"],
                    "isPrimaryKey": row["pk"] == 1,
                }
            )

        schema.append({"name": table_name, "columns": columns})

    return schema


async def export_state() -> Dict[str, Any]:
    """Return the entire database state, grouped by table."""

    t0 = time.monotonic()
    async with async_session_maker() as db_session:
        logger.info("Fetching database schema for state export...")
        schema = await get_database_schema(db_session)
        tables = await _get_all_tables(db_session)
        state: Dict[str, List[Dict[str, Any]]] = {}
        for table_name in tables:
            try:
                state[table_name] = await _get_table_rows(db_session, table_name)
            except Exception as exc:  # pragma: no cover - best effort logging
                logger.warning("Failed to read table '%s': %s", table_name, exc)
                state[table_name] = []
        elapsed = time.monotonic() - t0
        logger.info("Exported %s tables with schema in %.3f seconds", len(tables), elapsed)
        return {"schema": schema, "state": state}


# Bytes per chunk handed to the ASGI server. Large enough that per-send overhead
# is negligible, small enough that memory stays flat however big the DB is.
STREAM_CHUNK_BYTES = 1024 * 1024
# Rows fetched from SQLite per cursor step. Bounds memory by rows, not by table.
STREAM_YIELD_PER = 500


def _dumps(value: Any) -> bytes:
    """Encode exactly as Starlette's JSONResponse does, so the streamed body is
    the same bytes the buffered endpoint sent, not merely an equal document."""
    text_ = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return text_.encode("utf-8")


async def stream_state_bytes(chunk_size: int = STREAM_CHUNK_BYTES) -> AsyncIterator[bytes]:
    """Yield the complete state export as one JSON document, incrementally.

    The wire format is byte-for-byte what the buffered ``export_state()``
    response used to be::

        {"schema": [...], "state": {table: [rows]}}

    so a client that calls ``.json()`` sees no difference, and the server never
    holds the whole database. Memory is bounded by ``STREAM_YIELD_PER`` rows,
    one encoded row and one chunk, not by the size of the DB.

    Two properties matter more than speed:

    - **One snapshot.** SQLite's legacy transaction mode does not BEGIN for a
      SELECT, so without the explicit BEGIN each table would be read at a
      different moment and a concurrent write could mix versions.
    - **A read failure aborts the stream.** ``export_state()`` substitutes ``[]``
      for a table it cannot read; here that would produce a complete-looking
      document that silently lacks a table. A truncated body fails to parse,
      which is the honest outcome: the client discards it and retries.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    t0 = time.monotonic()
    total_rows = 0
    async with async_session_maker() as db_session:
        await db_session.execute(text("BEGIN"))
        schema = await get_database_schema(db_session)
        yield b'{"schema":' + _dumps(schema) + b',"state":{'
        for index, table in enumerate(schema):
            table_name = table["name"]
            yield (b"," if index else b"") + _dumps(table_name) + b":["
            quoted_table_name = '"' + table_name.replace('"', '""') + '"'
            result = await db_session.stream(
                text(f"SELECT * FROM {quoted_table_name}"),
                execution_options={"yield_per": STREAM_YIELD_PER},
            )
            columns = list(result.keys())
            buffer = bytearray()
            first_partition = True
            try:
                async for partition in result.partitions(STREAM_YIELD_PER):
                    rows = [
                        {key: _serialize_value(value) for key, value in zip(columns, row, strict=True)}
                        for row in partition
                    ]
                    # One encoder call per partition; strip the list brackets so
                    # successive partitions join into the table's single array.
                    if not first_partition:
                        buffer += b","
                    first_partition = False
                    buffer += _dumps(rows)[1:-1]
                    total_rows += len(rows)
                    if len(buffer) >= chunk_size:
                        yield bytes(buffer)
                        buffer.clear()
            finally:
                await result.close()
            buffer += b"]"
            yield bytes(buffer)
        yield b"}}"
    elapsed = time.monotonic() - t0
    logger.info(
        "Streamed %s rows across %s tables in %.3f seconds", total_rows, len(schema), elapsed
    )


async def get_schema_impl() -> Dict[str, Any]:
    """Return only the complete database schema."""
    async with async_session_maker() as db_session:
        schema = await get_database_schema(db_session)
        return {"schema": schema}


async def _drop_dbchangelog_triggers(db_session: AsyncSession) -> List[str]:
    """Drop all dbchangelog triggers and return their names for later recreation."""
    result = await db_session.execute(
        text(
            "SELECT name FROM sqlite_master "
            "WHERE type='trigger' "
            "AND (name LIKE '%_ai' OR name LIKE '%_au' OR name LIKE '%_ad') "
            "ORDER BY name"
        )
    )
    trigger_names = [row[0] for row in result.fetchall()]
    for name in trigger_names:
        await db_session.execute(text(f'DROP TRIGGER IF EXISTS "{name}"'))
    return trigger_names


def _recreate_dbchangelog_triggers_sync() -> None:
    """Recreate dbchangelog triggers using the canonical script."""
    from pathlib import Path

    sys_path_entry = str(BACKEND_ROOT / "scripts")
    if sys_path_entry not in sys.path:
        sys.path.insert(0, sys_path_entry)

    from generate_dbchangelog_triggers import create_triggers_for_all_tables

    db_path = Path(DB_PATH)
    if not db_path.exists() or not STATE_SCHEMA_PATH.exists():
        logger.warning("DB or state_schema.json not found; skipping trigger recreation")
        return

    create_triggers_for_all_tables(db_path, STATE_SCHEMA_PATH, verbose=False)


async def restore_state(payload_state: Dict[str, Any]) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""

    _validate_state_payload(payload_state)

    triggers_were_dropped = False

    async with async_session_maker() as db_session:
        try:
            await db_session.execute(text("PRAGMA foreign_keys = OFF"))

            # Drop dbchangelog triggers to avoid O(n²) overhead during bulk restore
            dropped = await _drop_dbchangelog_triggers(db_session)
            if dropped:
                triggers_were_dropped = True
                logger.info("Dropped %d dbchangelog triggers for bulk restore", len(dropped))

            existing_tables = await _get_all_tables(db_session)
            for table_name in existing_tables:
                try:
                    await _clear_table(db_session, table_name)
                except Exception as exc:
                    logger.warning("Failed to clear table '%s': %s", table_name, exc)

            inserted_counts: Dict[str, int] = {}
            for table_name, rows in payload_state.items():
                columns = await _get_table_columns(db_session, table_name)
                if not columns:
                    logger.warning("Table '%s' not found or has no columns; skipping", table_name)
                    inserted_counts[table_name] = 0
                    continue
                await _insert_table_rows(db_session, table_name, columns, rows)
                inserted_counts[table_name] = len(rows)

            await db_session.execute(text("PRAGMA foreign_keys = ON"))
            await db_session.commit()
        except HTTPException:
            raise
        except Exception as exc:
            await db_session.rollback()
            try:
                await db_session.execute(text("PRAGMA foreign_keys = ON"))
            except Exception:  # pragma: no cover
                pass
            raise HTTPException(status_code=500, detail=f"Failed to restore state: {exc}") from exc

    # Recreate triggers outside the session, using the canonical script logic
    if triggers_were_dropped:
        try:
            _recreate_dbchangelog_triggers_sync()
            logger.info("Recreated dbchangelog triggers after restore")
        except Exception as exc:
            logger.warning("Failed to recreate dbchangelog triggers: %s", exc)

    return {
        "message": "State restored successfully",
        "tables_restored": len(inserted_counts),
        "row_counts": inserted_counts,
    }