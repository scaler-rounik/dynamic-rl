"""State export/import helpers for the environment database."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
import struct
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import (
    AbstractSet,
    Any,
    AsyncIterator,
    Deque,
    Dict,
    Iterator,
    List,
    Mapping,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from fastapi import HTTPException
from sqlalchemy import column as sa_column
from sqlalchemy import event, text
from sqlalchemy import table as sa_table
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]

DB_PATH = str(settings.database_path)
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"
engine = create_async_engine(DATABASE_URL, echo=False, future=True)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
    """This engine had no `connect` listener at all, so it took SQLite's defaults.

    `busy_timeout` of 0 means a statement that meets a held lock fails at once rather
    than waiting. `foreign_keys` is deliberately NOT set here: this module toggles it
    off and on around bulk state loads, and forcing it on per connection would fight
    that. See `app/db/session.py` for the synchronous engine's pragmas.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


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

EXPECTED_TABLES: Dict[str, List[str]] = STATE_SCHEMA.get("state", {})
if not EXPECTED_TABLES:  # pragma: no cover
    raise RuntimeError(
        f"State schema at {STATE_SCHEMA_PATH} is empty or missing the 'state' key."
    )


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


_SAFE_IDENTIFIER_RE: re.Pattern[str] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")


def _validate_identifier(name: str, kind: str = "identifier") -> str:
    """Validate that a SQL identifier contains only safe characters.

    Raises HTTPException if the name contains characters that could
    allow SQL injection when used inside double-quoted identifiers.
    """
    if not name or not _SAFE_IDENTIFIER_RE.match(name):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {kind} name: {name!r}",
        )
    return name


async def _get_table_columns(db_session: AsyncSession, table_name: str) -> List[str]:
    _validate_identifier(table_name, "table")
    quoted_table_name = f'"{table_name}"'
    result = await db_session.execute(text(f"PRAGMA table_info({quoted_table_name})"))
    rows = result.mappings().all()
    return [row["name"] for row in rows]


async def _get_table_rows(db_session: AsyncSession, table_name: str) -> List[Dict[str, Any]]:
    _validate_identifier(table_name, "table")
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


async def get_database_schema(db_session: AsyncSession) -> List[Dict[str, Any]]:
    """Get the complete database schema with table and column information.

    Returns:
        List of tables with their column definitions (flat structure).
        Each table contains: name, columns
        Each column contains: name, type, nullable, defaultValue, isPrimaryKey
    """
    tables = await _get_all_tables(db_session)

    schema = []
    for table_name in tables:
        _validate_identifier(table_name, "table")
        quoted_table_name = f'"{table_name}"'
        result = await db_session.execute(text(f"PRAGMA table_info({quoted_table_name})"))
        rows = result.mappings().all()

        columns = []
        for row in rows:
            columns.append({
                "name": row["name"],
                "type": row["type"],
                "nullable": row["notnull"] == 0,
                "defaultValue": row["dflt_value"],
                "isPrimaryKey": row["pk"] == 1,
            })

        schema.append({"name": table_name, "columns": columns})

    return schema


def _validate_state_payload(state: Dict[str, Any]) -> None:
    expected_table_names: Set[str] = set(EXPECTED_TABLES.keys())
    received_table_names: Set[str] = set(state.keys())
    missing_tables = expected_table_names - received_table_names
    # Only reject if required tables are missing; extra tables are allowed
    # (e.g. dbchangelog, sqlite_sequence may be present in exported state)
    if missing_tables:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid state payload; missing tables: {sorted(missing_tables)}",
        )

    for table_name, rows in state.items():
        if not isinstance(rows, list):
            raise HTTPException(
                status_code=400,
                detail=f"Table '{table_name}' must be an array of row objects",
            )
        # Skip column validation for tables not in expected schema (extra tables)
        if table_name not in EXPECTED_TABLES:
            continue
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
    _validate_identifier(table_name, "table")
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
    _validate_identifier(table_name, "table")
    for col in columns:
        _validate_identifier(col, "column")

    # Use SQLAlchemy core constructs to avoid CodeQL raw-SQL warnings
    tbl = sa_table(table_name, *[sa_column(c) for c in columns])
    insert_stmt = tbl.insert()

    columns_set: Set[str] = set(columns)
    total_rows: int = len(rows)
    for i in range(0, total_rows, batch_size):
        batch: List[Dict[str, Any]] = rows[i : i + batch_size]
        batch_params: List[Dict[str, Any]] = [
            {col: row.get(col) for col in columns if col in columns_set}
            for row in batch
        ]
        try:
            await db_session.execute(insert_stmt, batch_params)
        except Exception as exc:
            logger.warning("Failed to insert batch into '%s': %s", table_name, exc)
        if total_rows > 100_000 and i + batch_size < total_rows:
            logger.info("Inserted %s/%s rows into %s...", i + len(batch), total_rows, table_name)


async def export_state() -> Dict[str, Any]:
    """Return the entire database state with schema, grouped by table.

    Returns:
        Dict containing:
        - schema: List of tables with their column definitions (flat structure)
        - state: All environment state organized by table name
    """

    t0 = time.monotonic()
    async with async_session_maker() as db_session:
        # Fetch database schema
        logger.info("Fetching database schema...")
        schema = await get_database_schema(db_session)
        t_schema = time.monotonic()
        logger.info("Fetched schema in %.3f seconds", t_schema - t0)

        # Fetch state data (existing logic)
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


# One chunk on the wire. Small enough that the first byte leaves at once and a
# client sees progress; large enough that a million-row table is not a million
# ASGI sends. Buffering 50 MB before the first flush — as one earlier variant
# did — makes a "streamed" response behave exactly like a buffered one.
# Rows are gathered until their encoded size reaches this, so memory is bounded
# by bytes, not rows: 500 rows of a base64 attachment table were ~300 MB.
STREAM_CHUNK_BYTES = 1024 * 1024
# json_object() takes two arguments per column and SQLite caps a function at
# 127 arguments in older builds, so wide tables are built from several objects.
_JSON_OBJECT_MAX_COLUMNS = 60
_ROWID_ALIASES = frozenset({"rowid", "_rowid_", "oid"})

# {table: {column, ...}} — columns sent as null in every row.
StateExclusions = Mapping[str, AbstractSet[str]]


def _dumps(value: Any) -> bytes:
    """Encode exactly as Starlette's JSONResponse does, so the streamed body is
    the same bytes the buffered endpoint sent — not merely an equal document."""
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


@lru_cache(maxsize=1)
def _sqlite_json_matches_python() -> bool:
    """Whether this SQLite build's json_object() escapes text and integers
    byte-for-byte like ``_dumps``. Checked once against the linked library, so
    a build that escapes differently silently takes the Python path instead."""
    samples: List[Any] = [
        "".join(chr(code) for code in range(128)),
        "\u0080\u009f\u00a0\u2028\u2029\ufeff\uffff\U0001f600 caf\u00e9 \u4e2d",
        "",
        0,
        -(2**63),
        2**63 - 1,
        None,
    ]
    try:
        with closing(sqlite3.connect(":memory:")) as con:
            for value in samples:
                (built,) = con.execute("SELECT json_object('k\"\u00e9', ?)", (value,)).fetchone()
                if built.encode("utf-8") != _dumps({'k"\u00e9': value}):
                    return False
    except sqlite3.Error:
        return False
    return True


def _python_row(columns: List[str], row: Sequence[Any], excluded: AbstractSet[str]) -> str:
    return _dumps(
        {
            column: None if column in excluded else _serialize_value(value)
            for column, value in zip(columns, row, strict=True)
        }
    ).decode("utf-8")


def _json_object_select(
    quoted_table: str, columns: List[str], excluded: AbstractSet[str]
) -> Tuple[str, bool]:
    """``SELECT`` that has SQLite build each row's JSON.

    json_object() reproduces ``_dumps`` for TEXT, INTEGER and NULL. A BLOB is
    sent as ``hex()``, as ``_serialize_value`` does. REAL is the one value it
    renders differently (``1.0e+16`` against Python's ``1e+16``, 15 significant
    digits against the shortest round-trip), so a row holding one comes back
    with a NULL document and its rowid, and is encoded in Python instead.

    Returns the SQL and whether its first column carries that rowid.
    """
    members: List[str] = []
    real_checks: List[str] = []
    for column in columns:
        if column in excluded:
            members.append(f"{_quote_literal(column)}, NULL")
            continue
        quoted = _quote_identifier(column)
        members.append(
            f"{_quote_literal(column)}, "
            f"CASE WHEN typeof({quoted}) = 'blob' THEN lower(hex({quoted})) ELSE {quoted} END"
        )
        real_checks.append(f"typeof({quoted}) = 'real'")
    groups = [
        f"json_object({', '.join(members[i : i + _JSON_OBJECT_MAX_COLUMNS])})"
        for i in range(0, len(members), _JSON_OBJECT_MAX_COLUMNS)
    ]
    if len(groups) == 1:
        document = groups[0]
    else:
        # Every value is a string, number or null, so a group's text never
        # ends in "}" except its own closing brace.
        inner = " || ',' || ".join(f"rtrim(ltrim({group}, '{{'), '}}')" for group in groups)
        document = f"'{{' || {inner} || '}}'"
    if not real_checks:
        return f"SELECT NULL, {document} FROM {quoted_table}", False
    has_real = " OR ".join(real_checks)
    return (
        f"SELECT CASE WHEN {has_real} THEN rowid END, "
        f"CASE WHEN {has_real} THEN NULL ELSE {document} END FROM {quoted_table}",
        True,
    )


def _iter_table_rows(
    con: sqlite3.Connection, table_name: str, columns: List[str], excluded: AbstractSet[str]
) -> Iterator[str]:
    """Each row of one table as its encoded JSON object, in ``SELECT *`` order."""
    quoted_table = _quote_identifier(table_name)
    use_sqlite = _sqlite_json_matches_python() and bool(columns)
    if use_sqlite:
        sql, needs_rowid = _json_object_select(quoted_table, columns, excluded)
        # A REAL row is re-read by rowid; without one (WITHOUT ROWID, or a
        # column shadowing the name) the whole table is encoded in Python.
        if needs_rowid and _ROWID_ALIASES & {column.lower() for column in columns}:
            use_sqlite = False
        elif needs_rowid:
            try:
                con.execute(f"SELECT rowid FROM {quoted_table} LIMIT 0")
            except sqlite3.OperationalError:
                use_sqlite = False
    if not use_sqlite:
        cursor = con.execute(f"SELECT * FROM {quoted_table}")
        names = [description[0] for description in cursor.description or ()]
        for row in cursor:
            yield _python_row(names, row, excluded)
        return
    for rowid, document in con.execute(sql):
        if document is not None:
            yield document
            continue
        cursor = con.execute(f"SELECT * FROM {quoted_table} WHERE rowid = ?", (rowid,))
        names = [description[0] for description in cursor.description or ()]
        yield _python_row(names, cursor.fetchone(), excluded)


def _read_schema(con: sqlite3.Connection) -> List[Dict[str, Any]]:
    """``get_database_schema`` on a plain connection, so it shares the snapshot."""
    tables = [
        name
        for (name,) in con.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_prisma%' "
            "ORDER BY name"
        )
    ]
    schema: List[Dict[str, Any]] = []
    for table_name in tables:
        _validate_identifier(table_name, "table")
        columns = [
            {
                "name": name,
                "type": col_type,
                "nullable": notnull == 0,
                "defaultValue": default,
                "isPrimaryKey": pk == 1,
            }
            for _cid, name, col_type, notnull, default, pk in con.execute(
                f'PRAGMA table_info("{table_name}")'
            )
        ]
        schema.append({"name": table_name, "columns": columns})
    return schema


def _iter_state_chunks(
    con: sqlite3.Connection, chunk_size: int, exclude: StateExclusions
) -> Iterator[bytes]:
    total_rows = 0
    started = time.monotonic()
    schema = _read_schema(con)
    yield b'{"schema":' + _dumps(schema) + b',"state":{'
    for index, table in enumerate(schema):
        table_name = table["name"]
        columns = [column["name"] for column in table["columns"]]
        parts: List[str] = []
        size = 0
        head = (b"," if index else b"") + _dumps(table_name) + b":["
        for row in _iter_table_rows(con, table_name, columns, exclude.get(table_name, frozenset())):
            parts.append(row)
            size += len(row)
            total_rows += 1
            if size >= chunk_size:
                yield head + ",".join(parts).encode("utf-8")
                head = b","
                parts.clear()
                size = 0
        if parts:
            yield head + ",".join(parts).encode("utf-8") + b"]"
        else:
            # After a flush ``head`` is the separator for a row that never came.
            yield (b"" if head == b"," else head) + b"]"
    yield b"}}"
    logger.info("Streamed %s rows in %.3f seconds", total_rows, time.monotonic() - started)


async def stream_state_bytes(
    chunk_size: int = STREAM_CHUNK_BYTES, exclude: Optional[StateExclusions] = None
) -> AsyncIterator[bytes]:
    """Yield the complete state export as one JSON document, incrementally.

    The wire format is byte-for-byte the shape of ``export_state()``::

        {"schema": [...], "state": {table: [rows]}}

    so a client that calls ``.json()`` sees no difference, and one that reads
    the body as it arrives never holds the whole database. Memory is bounded by
    one chunk of ``chunk_size`` bytes and the row being read — not by the DB.

    ``exclude`` maps a table to columns sent as ``null`` in every row; the row
    and the key stay. Tables or columns it names that do not exist are ignored.

    Rows are read on a plain ``sqlite3`` connection in a worker thread, and
    SQLite builds each row's JSON itself (see ``_json_object_select``) — the
    same bytes, without a Python dict per row.

    Two properties matter more than speed:

    - **One snapshot.** SQLite's legacy transaction mode does not BEGIN for a
      SELECT, so without the explicit BEGIN each table would be read at a
      different moment and a concurrent write could mix versions.
    - **A read failure aborts the stream.** ``export_state()`` substitutes ``[]``
      for a table it cannot read; here that would produce a complete-looking
      document that silently lacks a table. A truncated body fails to parse,
      which is the honest outcome — the client discards it and retries.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    loop = asyncio.get_running_loop()
    # One thread owns the connection: every call on it, close included, runs
    # there in order, so a cancelled request never closes it mid-read.
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="state-stream")
    state: Dict[str, Any] = {}

    def _open() -> None:
        con = sqlite3.connect(DB_PATH, isolation_level=None)
        state["con"] = con
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("BEGIN")
        state["chunks"] = _iter_state_chunks(con, chunk_size, exclude or {})

    def _next() -> Optional[bytes]:
        return next(state["chunks"], None)

    def _close() -> None:
        chunks = state.get("chunks")
        if chunks is not None:
            chunks.close()
        con = state.get("con")
        if con is not None:
            con.close()

    try:
        await loop.run_in_executor(worker, _open)
        # The next chunk is read while this one is being sent.
        pending = loop.run_in_executor(worker, _next)
        while True:
            chunk = await pending
            if chunk is None:
                break
            pending = loop.run_in_executor(worker, _next)
            yield chunk
    finally:
        worker.submit(_close)
        worker.shutdown(wait=False)


# gzip member header: deflate, no name, mtime 0, "fastest" flag, unknown OS.
_GZIP_HEADER = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x04\xff"
# A final, empty deflate block: closes a stream whose blocks were all sync-flushed.
_DEFLATE_END = b"\x03\x00"
# zlib manages well under 100 MB/s on one core at level 1, a fraction of what
# the plain stream sends, so chunks are compressed on several threads at once.
GZIP_WORKERS = 4


async def gzip_stream(chunks: AsyncIterator[bytes], level: int = 1) -> AsyncIterator[bytes]:
    """gzip ``chunks`` as they arrive, as one gzip member.

    Each chunk is deflated on its own and ends on a sync flush, so the pieces
    join into a single valid deflate stream (pigz does the same). That lets
    ``GZIP_WORKERS`` threads compress in parallel — zlib releases the GIL — and
    a client receives every chunk as soon as it is compressed rather than when
    zlib's window fills. At most ``GZIP_WORKERS`` chunks are in flight, so
    memory stays flat. The CRC is accumulated in order on one more thread.
    """
    pool = ThreadPoolExecutor(max_workers=GZIP_WORKERS, thread_name_prefix="state-gzip")
    crc_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="state-gzip-crc")
    crc = [0]
    size = 0

    def _deflate(chunk: bytes) -> bytes:
        compressor = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
        return compressor.compress(chunk) + compressor.flush(zlib.Z_SYNC_FLUSH)

    def _update_crc(chunk: bytes) -> None:
        crc[0] = zlib.crc32(chunk, crc[0])

    pending: Deque[asyncio.Future[bytes]] = deque()
    try:
        yield _GZIP_HEADER
        async for chunk in chunks:
            if not chunk:
                continue
            size += len(chunk)
            # Single worker, so the CRC sees the chunks in order.
            crc_worker.submit(_update_crc, chunk)
            pending.append(asyncio.wrap_future(pool.submit(_deflate, chunk)))
            while pending and (len(pending) >= GZIP_WORKERS or pending[0].done()):
                yield await pending.popleft()
        while pending:
            yield await pending.popleft()
        await asyncio.wrap_future(crc_worker.submit(lambda: None))
        yield _DEFLATE_END + struct.pack("<II", crc[0], size & 0xFFFFFFFF)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        crc_worker.shutdown(wait=False, cancel_futures=True)
        aclose = getattr(chunks, "aclose", None)
        if aclose is not None:
            await aclose()


async def restore_state(payload_state: Dict[str, Any]) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""

    _validate_state_payload(payload_state)

    async with async_session_maker() as db_session:
        saved_triggers: List[Dict[str, str]] = []
        try:
            # Drop triggers to prevent changelog entries during restore
            result = await db_session.execute(
                text("SELECT name, sql FROM sqlite_master WHERE type='trigger'")
            )
            saved_triggers = [{"name": row[0], "sql": row[1]} for row in result.fetchall() if row[1]]
            for trigger in saved_triggers:
                # Sanitize trigger name — only allow alphanumeric and underscores
                safe_name = "".join(c for c in trigger["name"] if c.isalnum() or c == "_")
                if safe_name:
                    await db_session.execute(text(f"DROP TRIGGER IF EXISTS [{safe_name}]"))

            await db_session.execute(text("PRAGMA foreign_keys = OFF"))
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
                try:
                    await _insert_table_rows(db_session, table_name, columns, rows)
                    inserted_counts[table_name] = len(rows)
                except Exception as exc:
                    logger.warning("Failed to insert rows into '%s': %s", table_name, exc)
                    inserted_counts[table_name] = 0

            await db_session.execute(text("PRAGMA foreign_keys = ON"))

            # Recreate triggers
            for trigger in saved_triggers:
                try:
                    await db_session.execute(text(trigger["sql"]))
                except Exception as exc:
                    logger.warning("Failed to recreate trigger '%s': %s", trigger["name"], exc)

            await db_session.commit()
        except HTTPException:
            raise
        except Exception as exc:
            await db_session.rollback()
            try:
                await db_session.execute(text("PRAGMA foreign_keys = ON"))
                # Recreate triggers on failure too
                for trigger in saved_triggers:
                    try:
                        await db_session.execute(text(trigger["sql"]))
                    except Exception:
                        pass
                await db_session.commit()
            except Exception:  # pragma: no cover
                pass
            raise HTTPException(status_code=500, detail=f"Failed to restore state: {exc}") from exc

    return {
        "message": "State restored successfully",
        "tables_restored": len(inserted_counts),
        "row_counts": inserted_counts,
    }
