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
    return "'" + str(value).replace("'", "''") + "'"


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
