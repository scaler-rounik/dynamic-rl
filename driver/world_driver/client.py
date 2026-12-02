"""Talking to a running clone: HTTP, its SQL endpoint, introspection and the change log.

Everything goes through the clone's own HTTP surface (`POST /api/sql`, its API routes). Tests swap in
`LocalTransport`, which runs the same SQL against a local SQLite file.
"""

from __future__ import annotations

import base64
import json
import os
import sqlite3
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Protocol

import httpx

from . import sqlutil
from .sqlutil import ident, lit

CHANGELOG = "dbchangelog"
TRIGGER_AUTHOR = "System Trigger"


class SqlError(RuntimeError):
    """The clone's SQL endpoint refused or failed a statement."""


class Transport(Protocol):
    def sql(self, statement: str) -> dict[str, Any]: ...
    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response: ...
    def close(self) -> None: ...


class HttpTransport:
    """HTTP to a clone. `auth` is `none` or a mapping of env var names ({"user": X, "password": Y} or {"key": Z})."""

    def __init__(self, base_url: str, auth: Any = "none", timeout: float = 60.0):
        headers = {}
        token = _basic_token(auth)
        if token:
            headers["Authorization"] = f"Basic {token}"
        self.base_url = base_url.rstrip("/")
        self._opts = {"base_url": self.base_url, "headers": headers, "timeout": timeout, "follow_redirects": False}
        self.http = httpx.Client(**self._opts)

    def sql(self, statement: str) -> dict[str, Any]:
        import time

        for attempt in range(6):
            resp = self.http.post("/api/sql", json={"sql": sqlutil.escape_binds(statement)})
            if resp.status_code != 200:
                raise SqlError(f"/api/sql answered {resp.status_code}: {resp.text[:300]}")
            body = resp.json()
            if body.get("success"):
                return body
            err = str(body.get("error"))
            # SQLite's busy error is transient (a long read elsewhere holds the lock) and the statement did not run
            if "database is locked" not in err or attempt == 5:
                raise SqlError(err[:2000])
            time.sleep(0.4 * (attempt + 1))
        raise SqlError("unreachable")

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        resp = self.http.request(method, path, **kwargs)
        if resp.status_code >= 500:  # a crashed handler can leave the server closing this connection: start fresh
            self.http.close()
            self.http = httpx.Client(**self._opts)
        return resp

    def close(self) -> None:
        self.http.close()


def _basic_token(auth: Any) -> str | None:
    """Basic-auth token from env var *names* in clones.yaml; the secrets themselves never touch disk."""
    if not auth or auth == "none":
        return None
    if isinstance(auth, dict):
        if "key" in auth:
            return os.environ.get(auth["key"]) or None
        user, password = os.environ.get(auth.get("user", "")), os.environ.get(auth.get("password", ""))
        if user and password:
            return base64.b64encode(f"{user}:{password}".encode()).decode()
    return None


class LocalTransport:
    """Runs SQL against a local SQLite file, mimicking `/api/sql` (one statement, autocommit). For tests."""

    def __init__(self, path: str, routes: dict[str, Any] | None = None):
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.routes = routes or {}  # "GET /api/x" -> JSON body (or callable returning one)

    def sql(self, statement: str) -> dict[str, Any]:
        try:
            cur = self.conn.execute(statement)
        except sqlite3.Error as exc:
            raise SqlError(str(exc)) from exc
        if cur.description is not None:
            return {"success": True, "data": [dict(r) for r in cur.fetchall()]}
        return {"success": True, "rows_affected": cur.rowcount}

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Routes: "METHOD /path/{param}" -> JSON body, or a callable(transport, params, json) -> body."""
        import re as _re

        path = path.split("?")[0]
        for key, handler in self.routes.items():
            m_method, m_path = key.split(" ", 1)
            pattern = "^" + _re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", m_path) + "$"
            m = _re.match(pattern, path)
            if m_method == method.upper() and m:
                body = handler(self, m.groupdict(), kwargs.get("json")) if callable(handler) else handler
                return httpx.Response(200, json=body)
        return httpx.Response(404, json={"detail": "Not Found"})

    def close(self) -> None:
        self.conn.close()


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    notnull: bool
    default: Any
    pk: int  # position in the primary key, 0 = not part of it


@dataclass(frozen=True)
class ForeignKey:
    column: str
    ref_table: str
    ref_column: str | None


@dataclass
class Change:
    """One change-log row, parsed."""

    id: int
    table: str
    op: str  # INSERT | UPDATE | DELETE
    rowid: int | None
    old: dict[str, Any] | None
    new: dict[str, Any] | None
    author: str
    change_id: str
    raw_details: str = field(repr=False, default="")

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Change":
        details = json.loads(row.get("details") or "{}")
        return cls(
            id=int(row["id"]),
            table=details.get("table", ""),
            op=details.get("operation", ""),
            rowid=details.get("rowid"),
            old=details.get("old_values"),
            new=details.get("new_values"),
            author=row.get("author", ""),
            change_id=row.get("change_id", ""),
            raw_details=row.get("details") or "",
        )


class CloneClient:
    def __init__(self, name: str, transport: Transport):
        self.name = name
        self.t = transport
        self._columns: dict[str, list[Column]] = {}
        self._fks: dict[str, list[ForeignKey]] = {}

    @classmethod
    def http(cls, name: str, url: str, auth: Any = "none") -> "CloneClient":
        return cls(name, HttpTransport(url, auth))

    # ── SQL ────────────────────────────────────────────────────────────────
    def query(self, statement: str) -> list[dict[str, Any]]:
        return self.t.sql(statement).get("data") or []

    def execute(self, statement: str) -> int:
        body = self.t.sql(statement)
        return int(body.get("rows_affected") or 0)

    def scalar(self, statement: str) -> Any:
        rows = self.query(statement)
        return next(iter(rows[0].values())) if rows else None

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.t.request("GET", path, **kwargs)

    def close(self) -> None:
        self.t.close()

    # ── introspection ──────────────────────────────────────────────────────
    @cached_property
    def tables(self) -> list[str]:
        rows = self.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        return [r["name"] for r in rows]

    def columns(self, table: str) -> list[Column]:
        if table not in self._columns:
            rows = self.query(f"SELECT * FROM pragma_table_info({lit(table)})")
            self._columns[table] = [
                Column(r["name"], (r["type"] or "").upper(), bool(r["notnull"]), r["dflt_value"], int(r["pk"]))
                for r in rows
            ]
        return self._columns[table]

    def readable(self, table: str, alias: str = "") -> str:
        """Column list for SELECT that leaves out BLOB columns (/api/sql cannot return bytes)."""
        pre = f"{alias}." if alias else ""
        cols = [c.name for c in self.columns(table) if not (c.type in ("BLOB", "BYTEA") or "BINARY" in c.type)]
        return ", ".join(f"{pre}{ident(x)}" for x in cols) or f"{pre}rowid"

    def primary_key(self, table: str) -> list[str]:
        cols = sorted((c for c in self.columns(table) if c.pk), key=lambda c: c.pk)
        return [c.name for c in cols]

    def foreign_keys(self, table: str) -> list[ForeignKey]:
        if table not in self._fks:
            rows = self.query(f"SELECT * FROM pragma_foreign_key_list({lit(table)})")
            self._fks[table] = [ForeignKey(r["from"], r["table"], r["to"]) for r in rows]
        return self._fks[table]

    def unique_columns(self, table: str) -> set[str]:
        """Columns that carry a single-column UNIQUE index (besides the primary key)."""
        out: set[str] = set()
        for idx in self.query(f"SELECT name FROM pragma_index_list({lit(table)}) WHERE \"unique\" = 1"):
            cols = self.query(f"SELECT name FROM pragma_index_info({lit(idx['name'])})")
            if len(cols) == 1 and cols[0]["name"]:
                out.add(cols[0]["name"])
        return out

    def unique_groups(self, table: str) -> list[list[str]]:
        """Multi-column UNIQUE indexes, as column lists."""
        out = []
        for idx in self.query(f"SELECT name FROM pragma_index_list({lit(table)}) WHERE \"unique\" = 1"):
            cols = [r["name"] for r in self.query(f"SELECT name FROM pragma_index_info({lit(idx['name'])}) ORDER BY seqno")]
            if len(cols) > 1 and all(cols):
                out.append(cols)
        return out

    def row_count(self, table: str) -> int:
        return int(self.scalar(f"SELECT count(*) FROM {ident(table)}") or 0)

    def distinct_values(self, table: str, column: str, limit: int = 21, sample: int = 20000) -> list[tuple[Any, int]]:
        """Most common values of a column over (at most) the newest `sample` rows; bounded for huge tables."""
        rows = self.query(
            f"SELECT v, count(*) AS n FROM (SELECT {ident(column)} AS v FROM {ident(table)} "
            f"ORDER BY rowid DESC LIMIT {int(sample)}) GROUP BY v ORDER BY n DESC, v LIMIT {int(limit)}"
        )
        return [(r["v"], int(r["n"])) for r in rows]

    @cached_property
    def changelog_tables(self) -> set[str]:
        """Tables whose insert/update/delete triggers write the change log (the only tables we can undo)."""
        rows = self.query(
            f"SELECT tbl_name FROM sqlite_master WHERE type='trigger' AND sql LIKE '%INSERT INTO {CHANGELOG}%'"
        )
        return {r["tbl_name"] for r in rows}

    def has_changelog(self) -> bool:
        return CHANGELOG in self.tables

    # ── change log ─────────────────────────────────────────────────────────
    def marker(self) -> int:
        return int(self.scalar(f"SELECT COALESCE(MAX(id), 0) AS m FROM {CHANGELOG}") or 0)

    def since(self, marker: int, upto: int | None = None, page: int = 500) -> list[Change]:
        out: list[Change] = []
        last = marker
        while True:
            bound = f" AND id <= {int(upto)}" if upto is not None else ""
            rows = self.query(
                f"SELECT id, change_id, author, details FROM {CHANGELOG} WHERE id > {int(last)}{bound} "
                f"ORDER BY id LIMIT {int(page)}"
            )
            out.extend(Change.from_row(r) for r in rows)
            if len(rows) < page:
                return out
            last = int(rows[-1]["id"])

    def rowids(self, table: str, condition_sql: str) -> list[int]:
        return [int(r["r"]) for r in self.query(f"SELECT rowid AS r FROM {ident(table)} WHERE {condition_sql}")]
