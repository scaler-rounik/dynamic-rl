"""Stream an app-state JSON export into a SQLite snapshot, memory-bounded.

For suites whose combined /api/state is too large to hold in memory
(multi_rl_radiology_technologist: ~2.8 GB, Excel alone 2.14 GB / 176 s), a suite
declares `STATE_SNAPSHOT = "sqlite"`. The grading sidecar (bundle.py) and the CU gate
(cuverify.py) then feed the FULL export through `convert()` and hand the judge
`initial_state.db` / `final_state.db` instead of the JSON documents. The judge prompt
already has that branch ("`.db` -- query it, do not load the whole file"), and
grade.py's `_find_final_state` prefers `.db`, so neither changes.

Accepted shapes (every row of every table, in stream order):
  hub combined   {"apps": {slug: {"schema": [...], "state": {table: [row, ...]}}, ...}}
  one app        {"schema": [...], "state": {table: [row, ...]}}
Each (app, table) becomes the SQLite table `<app>__<table>` (single-app: `<table>`)
with the export's own columns; `_tables(app, name, sqlite_table, primary_key, rows)`
indexes them. Scalars are stored as-is (JSON true/false as 1/0), nested values as
their JSON text. An app the hub could not fetch ({"error": ...}) or a stream that ends
early raises SnapshotError: a failed capture is infrastructure, never "no change".

Standalone on purpose: bundle.py embeds this file's source into the sidecar, which
runs the desktop image's own python3 (3.8+, stdlib only).
"""
from __future__ import annotations

import codecs
import json
import sqlite3

CHUNK = 1 << 20
BATCH = 5000
_WS = " \t\r\n"


class SnapshotError(Exception):
    """The export was incomplete or malformed; the snapshot must not be graded."""


class _Reader:
    """A character cursor over a byte stream, decoded incrementally."""

    def __init__(self, stream):
        self.stream = stream
        self.dec = codecs.getincrementaldecoder("utf-8")()
        self.buf = ""
        self.pos = 0
        self.eof = False
        self.dj = json.JSONDecoder()
        self.no_bulk_until = 0

    def _fill(self) -> bool:
        if self.eof:
            return False
        data = self.stream.read(CHUNK)
        if self.pos > CHUNK:
            self.no_bulk_until = max(0, self.no_bulk_until - self.pos)
            self.buf, self.pos = self.buf[self.pos:], 0
        if not data:
            self.eof = True
            self.buf += self.dec.decode(b"", final=True)
            return False
        self.buf += self.dec.decode(data)
        return True

    def peek(self) -> str:
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in _WS:
                self.pos += 1
            if self.pos < len(self.buf):
                return self.buf[self.pos]
            if not self._fill():
                raise SnapshotError("the state stream ended early")

    def expect(self, ch: str) -> None:
        got = self.peek()
        if got != ch:
            raise SnapshotError(f"expected {ch!r} at offset ~{self.pos}, found {got!r}")
        self.pos += 1

    def value(self):
        self.peek()
        while True:
            try:
                val, end = self.dj.raw_decode(self.buf, self.pos)
            except ValueError:
                if not self._fill():
                    raise SnapshotError("the state stream ended inside a value")
                continue
            # a bare number/literal may continue past the buffer's end
            if end == len(self.buf) and not self.eof and not isinstance(val, (dict, list, str)):
                if self._fill():
                    continue
            self.pos = end
            return val

    def rows_bulk(self) -> list:
        """Many whole rows at once: the buffered text up to the last `},{` parsed as one
        array by the C decoder, leaving the cursor on the next row. A `},{` inside a
        string cannot fool it: the cut would leave that string unterminated, the parse
        fails, and the caller falls back to one row at a time. [] when there is no cut."""
        if self.peek() != "{":
            return []
        if len(self.buf) - self.pos < CHUNK // 2 and not self.eof:
            self._fill()
        if self.pos < self.no_bulk_until:
            return []
        # Largest cut first, halving on a failed parse (a `},{` inside a string value
        # sits in the first half or the second): at most ~2x one parse per buffer.
        limit, rows = len(self.buf), None
        while rows is None:
            cut = self.buf.rfind("},{", self.pos, limit)
            if cut <= self.pos:
                self.no_bulk_until = self.pos + 1
                return []
            try:
                rows = json.loads("[" + self.buf[self.pos:cut + 1] + "]")
            except ValueError:
                if cut - self.pos < 4096:
                    self.no_bulk_until = cut + 2
                    return []
                limit = self.pos + (cut - self.pos) // 2
        if not all(isinstance(x, dict) for x in rows):
            return []
        self.pos = cut + 2          # past "}," -- on the next row's "{"
        return rows

    def sep(self, close: str) -> bool:
        """After an item: True when another item follows, False at `close`."""
        ch = self.peek()
        self.pos += 1
        if ch == ",":
            return True
        if ch == close:
            return False
        raise SnapshotError(f"expected ',' or {close!r}, found {ch!r}")

    def items_start(self, close: str) -> bool:
        """Just after an opening bracket: False when the container is empty."""
        if self.peek() == close:
            self.pos += 1
            return False
        return True

    def at_end(self) -> bool:
        try:
            self.peek()
        except SnapshotError:
            return True
        return False


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class _Writer:
    def __init__(self, conn):
        self.conn = conn
        self.cols: dict = {}
        # nested values are stored as their JSON text, without a per-cell type test
        sqlite3.register_adapter(dict, json.dumps)
        sqlite3.register_adapter(list, json.dumps)
        conn.execute('CREATE TABLE "_tables" (app TEXT, name TEXT, sqlite_table TEXT, '
                     'primary_key TEXT, rows INTEGER)')

    def table(self, app, name, schema_cols):
        """Declare `<app>__<table>`. With no schema columns it is created from its first
        rows (or, empty, with a placeholder column) so column order is the export's."""
        st = f"{app}__{name}" if app else name
        cols = list(schema_cols or [])
        if cols:
            self.conn.execute(f"CREATE TABLE {_q(st)} ({', '.join(_q(c) for c in cols)})")
        self.cols[st] = (cols, set(cols))
        return st

    def done(self, st):
        cols, _known = self.cols[st]
        if not cols:
            self.conn.execute(f'CREATE TABLE {_q(st)} ("_empty")')

    def rows(self, st, batch):
        cols, known = self.cols[st]
        if not cols and batch:
            first = list(batch[0])
            self.conn.execute(f"CREATE TABLE {_q(st)} ({', '.join(_q(c) for c in first)})")
            cols.extend(first)
            known.update(first)
        for row in batch:
            if len(row) != len(cols) or not known.issuperset(row):
                for k in row:
                    if k not in known:
                        self.conn.execute(f"ALTER TABLE {_q(st)} ADD COLUMN {_q(k)}")
                        cols.append(k)
                        known.add(k)
        if not cols:
            return
        sql = f"INSERT INTO {_q(st)} ({', '.join(_q(c) for c in cols)}) VALUES ({', '.join('?' * len(cols))})"
        # fast path: a row carrying exactly the table's columns, in its order
        self.conn.executemany(sql, [tuple(r.values()) if list(r) == cols
                                    else tuple(r.get(c) for c in cols) for r in batch])


def _schema_map(schema) -> dict:
    out = {}
    for t in schema or []:
        if isinstance(t, dict) and t.get("name"):
            cols = [c.get("name") for c in t.get("columns") or [] if isinstance(c, dict) and c.get("name")]
            pk = [c.get("name") for c in t.get("columns") or [] if isinstance(c, dict) and c.get("isPrimaryKey")]
            out[t["name"]] = (cols, pk)
    return out


def _state_obj(r: _Reader, w: _Writer, app: str, schema: dict) -> None:
    """The `{table: [row, ...], ...}` object, streamed row by row into SQLite."""
    r.expect("{")
    if not r.items_start("}"):
        return
    while True:
        name = r.value()
        r.expect(":")
        cols, pk = schema.get(name, ([], []))
        st = w.table(app, name, cols)
        n = 0
        r.expect("[")
        if r.items_start("]"):
            batch = []
            while True:
                bulk = r.rows_bulk()
                if bulk:
                    batch.extend(bulk)
                else:
                    row = r.value()
                    if not isinstance(row, dict):
                        raise SnapshotError(f"{app or '<app>'}.{name}: a row is not an object")
                    batch.append(row)
                if len(batch) >= BATCH:
                    w.rows(st, batch)
                    n += len(batch)
                    batch = []
                if not bulk and not r.sep("]"):
                    break
            w.rows(st, batch)
            n += len(batch)
        if n == 0:
            w.done(st)
        w.conn.execute('INSERT INTO "_tables" VALUES (?, ?, ?, ?, ?)',
                       (app, name, st, json.dumps(pk), n))
        if not r.sep("}"):
            return


def _body(r: _Reader, w: _Writer, app: str, key) -> None:
    """An app body's keys, the first one (`key`) already read with its colon.
    `schema` precedes `state` in every export (state_stream.py:149)."""
    schema: dict = {}
    seen_state = False
    while True:
        if key == "schema":
            schema = _schema_map(r.value())
        elif key == "state":
            seen_state = True
            _state_obj(r, w, app, schema)
        else:
            val = r.value()
            if key == "error":
                raise SnapshotError(f"app {app!r} could not be exported: {str(val)[:200]}")
        if not r.sep("}"):
            break
        key = r.value()
        r.expect(":")
    if not seen_state:
        raise SnapshotError(f"app {app!r}: the export has no state")


def _app(r: _Reader, w: _Writer, app: str) -> None:
    if r.peek() != "{":
        raise SnapshotError(f"app {app!r}: the export is not an object")
    r.pos += 1
    if not r.items_start("}"):
        raise SnapshotError(f"app {app!r}: the export is empty")
    key = r.value()
    r.expect(":")
    _body(r, w, app, key)


def convert(stream, db_path: str) -> dict:
    """Read a state export from a binary stream into a NEW SQLite file at db_path.
    Returns {app: tables}. Raises SnapshotError on a truncated or failed export."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    w = _Writer(conn)
    r = _Reader(stream)
    try:
        r.expect("{")
        first = r.value()
        r.expect(":")
        if first == "apps":
            r.expect("{")
            if r.items_start("}"):
                while True:
                    slug = r.value()
                    r.expect(":")
                    _app(r, w, slug)
                    if not r.sep("}"):
                        break
            r.expect("}")
        else:
            # a single app's own export: {"schema":..., "state":...}
            _body(r, w, "", first)
        if not r.at_end():
            raise SnapshotError("trailing data after the export")
        conn.commit()
        counts = {}
        for app, n in conn.execute('SELECT app, COUNT(*) FROM "_tables" GROUP BY app'):
            counts[app] = n
        return counts
    finally:
        conn.close()
