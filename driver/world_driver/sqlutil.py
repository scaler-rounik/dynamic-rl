"""Building SQL text for a clone's `/api/sql` endpoint.

The endpoint runs exactly one statement through SQLAlchemy `text()` with no parameters, so:
- values are inlined as literals (`lit`), identifiers quoted (`ident`);
- any `:word` (even inside a string literal) would be read as a bind parameter, so `escape_binds`
  prefixes those colons with a backslash, which SQLAlchemy turns back into a plain colon.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable, Mapping

# Same pattern SQLAlchemy uses to find bind parameters in text().
_BIND = re.compile(r"(?<![:\w\\]):(\w+)(?!:)")


def escape_binds(sql: str) -> str:
    return _BIND.sub(r"\\:\1", sql)


def ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def lit(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return "NULL"
        return repr(value)
    if isinstance(value, (bytes, bytearray)):
        return "X'" + bytes(value).hex() + "'"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, separators=(",", ":"), sort_keys=True)
    text = str(value)
    # SQLAlchemy text() reads ":word" as a bind parameter even inside a string, and its "\:" escape cannot express
    # ":star:" (a colon right after the word). So such colons never appear in the SQL: char(58) joins them back.
    parts = _BINDABLE.split(text)
    if len(parts) == 1:
        return "'" + text.replace("'", "''") + "'"
    return "(" + " || char(58) || ".join("'" + x.replace("'", "''") + "'" for x in parts) + ")"


_BINDABLE = re.compile(r"(?<![:\w]):(?=\w)")  # also after a backslash: "\\:x" must not become an escape


def where(conditions: Mapping[str, Any]) -> str:
    parts = []
    for col, val in conditions.items():
        parts.append(f"{ident(col)} IS NULL" if val is None else f"{ident(col)} = {lit(val)}")
    return " AND ".join(parts) or "1"


def insert(table: str, row: Mapping[str, Any]) -> str:
    cols = ", ".join(ident(c) for c in row)
    vals = ", ".join(lit(v) for v in row.values())
    return f"INSERT INTO {ident(table)} ({cols}) VALUES ({vals})"


def update(table: str, values: Mapping[str, Any], conditions: Mapping[str, Any]) -> str:
    sets = ", ".join(f"{ident(c)} = {lit(v)}" for c, v in values.items())
    return f"UPDATE {ident(table)} SET {sets} WHERE {where(conditions)}"


def delete(table: str, conditions: Mapping[str, Any]) -> str:
    return f"DELETE FROM {ident(table)} WHERE {where(conditions)}"


def in_list(values: Iterable[Any]) -> str:
    return "(" + ", ".join(lit(v) for v in values) + ")"
