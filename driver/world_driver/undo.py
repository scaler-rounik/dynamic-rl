"""Writes that can always be undone, using the clone's own change log as the undo log.

Every clone table with changelog triggers records, per row change, the operation, the table, the SQLite
rowid and the full old/new values. So:
- insert  -> delete by rowid
- update  -> write the old values back (only the columns that changed)
- delete  -> re-insert the old values (with the original rowid)

`Writer` performs the driver's own writes, then labels exactly the change-log rows they produced
(`author = 'world:<actor>'`), matched by table + rowid after the pre-write marker, so agent and human
rows are never relabelled. `revert` undoes a list of changes newest-first and, with `purge`, deletes the
change-log rows of both the original changes and the revert, leaving the change log as it was.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .client import CHANGELOG, TRIGGER_AUTHOR, Change, CloneClient, SqlError
from .sqlutil import ident, in_list, lit


def rowid_alias(client: CloneClient, table: str) -> str | None:
    """The INTEGER PRIMARY KEY column that is SQLite's rowid, if the table has one."""
    pk = [c for c in client.columns(table) if c.pk]
    if len(pk) == 1 and pk[0].type == "INTEGER":
        return pk[0].name
    return None


def revert_sql(client: CloneClient, change: Change) -> str | None:
    t = ident(change.table)
    if change.op == "INSERT":
        return f"DELETE FROM {t} WHERE rowid = {int(change.rowid)}"
    if change.op == "UPDATE":
        old, new = change.old or {}, change.new or {}
        diff = {k: v for k, v in old.items() if new.get(k) != v}
        if not diff:
            return None
        sets = ", ".join(f"{ident(k)} = {lit(v)}" for k, v in diff.items())
        return f"UPDATE {t} SET {sets} WHERE rowid = {int(change.rowid)}"
    if change.op == "DELETE":
        row: dict[str, Any] = dict(change.old or {})
        if rowid_alias(client, change.table) is None and change.rowid is not None:
            row = {"rowid": change.rowid, **row}
        cols = ", ".join("rowid" if c == "rowid" else ident(c) for c in row)
        return f"INSERT INTO {t} ({cols}) VALUES ({', '.join(lit(v) for v in row.values())})"
    raise ValueError(f"unknown change-log operation {change.op!r} in change {change.id}")


def _touch_keys(client: CloneClient, change: Change) -> set[tuple[str, int]]:
    keys = {(change.table, int(change.rowid))} if change.rowid is not None else set()
    alias = rowid_alias(client, change.table)
    if alias and change.old and isinstance(change.old.get(alias), int):
        keys.add((change.table, change.old[alias]))
    return keys


def _matching(changes: Iterable[Change], keys: set[tuple[str, int]], author: str = TRIGGER_AUTHOR) -> list[Change]:
    return [c for c in changes if c.author == author and c.rowid is not None and (c.table, int(c.rowid)) in keys]


def _delete_changelog_ids(client: CloneClient, ids: list[int]) -> None:
    for i in range(0, len(ids), 500):
        client.execute(f"DELETE FROM {CHANGELOG} WHERE id IN {in_list(ids[i:i + 500])}")


@dataclass
class RevertResult:
    reverted: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    purged: int = 0
    people: int = 0  # agent/human changes among those undone


def revert(client: CloneClient, changes: list[Change], purge: bool = True) -> RevertResult:
    result = RevertResult()
    before = client.marker()
    keys: set[tuple[str, int]] = set()
    for change in sorted(changes, key=lambda c: c.id, reverse=True):
        keys |= _touch_keys(client, change)
        try:
            stmt = revert_sql(client, change)
        except ValueError as exc:
            result.errors.append(str(exc))
            continue
        if stmt is None:
            result.skipped += 1
            continue
        try:
            client.execute(stmt)
            result.reverted += 1
        except SqlError as exc:
            result.errors.append(f"change {change.id} ({change.op} {change.table} rowid {change.rowid}): {exc}")
    if purge:
        produced = _matching(client.since(before), keys)
        ids = sorted({c.id for c in changes} | {c.id for c in produced})
        _delete_changelog_ids(client, ids)
        result.purged = len(ids)
    return result


class Writer:
    """The driver's writes for one event: run statements, then label exactly the change-log rows they made."""

    def __init__(self, client: CloneClient, actor: str):
        self.client = client
        self.author = f"world:{actor}"
        self.marker = client.marker()
        self.keys: set[tuple[str, int]] = set()
        self.statements: list[str] = []
        self.ops: list[dict[str, Any]] = []  # what replay needs: sql, table, rowids, inserted row
        self._inserts: list[tuple[str, Mapping[str, Any]]] = []

    def run(self, statement: str, table: str, rowids: Iterable[int] = (), row: Mapping[str, Any] | None = None) -> int:
        rowids = [int(r) for r in rowids]
        self.statements.append(statement)
        self.ops.append({"sql": statement, "table": table, "rowids": rowids, "row": dict(row) if row else None})
        affected = self.client.execute(statement)
        self.keys |= {(table, r) for r in rowids}
        if row is not None:
            self._inserts.append((table, row))
        return affected

    def insert(self, table: str, row: Mapping[str, Any]) -> None:
        cols = ", ".join(ident(c) for c in row)
        self.run(f"INSERT INTO {ident(table)} ({cols}) VALUES ({', '.join(lit(v) for v in row.values())})", table,
                 row=row)

    def update(self, table: str, rowids: list[int], values: Mapping[str, Any]) -> int:
        if not rowids:
            return 0
        sets = ", ".join(f"{ident(c)} = {lit(v)}" for c, v in values.items())
        return self.run(f"UPDATE {ident(table)} SET {sets} WHERE rowid IN {in_list(rowids)}", table, rowids)

    def delete(self, table: str, rowids: list[int]) -> int:
        if not rowids:
            return 0
        return self.run(f"DELETE FROM {ident(table)} WHERE rowid IN {in_list(rowids)}", table, rowids)

    def finish(self) -> list[Change]:
        """Label this event's change-log rows `world:<actor>`; returns them (with the new author)."""
        fresh = self.client.since(self.marker)
        for table, row in self._inserts:
            for c in fresh:
                if (c.op == "INSERT" and c.table == table and c.author == TRIGGER_AUTHOR and c.new is not None
                        and all(_same(c.new.get(k), v) for k, v in row.items() if k in c.new)):
                    self.keys.add((table, int(c.rowid)))
        mine = _matching(fresh, self.keys)
        if mine:
            self.client.execute(
                f"UPDATE {CHANGELOG} SET author = {lit(self.author)} WHERE id IN {in_list(c.id for c in mine)} "
                f"AND author = {lit(TRIGGER_AUTHOR)}"
            )
            for c in mine:
                c.author = self.author
        return mine


def _same(a: Any, b: Any) -> bool:
    if isinstance(b, bool):
        b = int(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    return a == b or str(a) == str(b)
