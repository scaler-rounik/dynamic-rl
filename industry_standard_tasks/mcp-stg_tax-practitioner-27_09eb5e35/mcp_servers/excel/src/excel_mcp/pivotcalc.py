"""What a PivotTable works out: its source rows grouped and summarised.

The app keeps only a PivotTable's definition (source range, the fields in each zone, their
selections and sort orders) and draws the table in the browser when the workbook is open
(``lib/pivotTable/dataHandler.ts``: ``calculatePivotTable``). ``calculate`` is a port of that
grouping and aggregation - filters, row and column keys, the summary functions, the order
of the keys and the totals - so the figures can be read without the browser. It returns
figures, not the drawn layout (indents, subtotal rows, collapsed groups).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import cmp_to_key
from typing import Any

from excel_mcp.a1 import Rect
from excel_mcp.cellcodec import Cell, js_parse_float, value_to_text
from excel_mcp.formula import FormulaError

Getter = Any   # (row, col) -> Cell | None


@dataclass
class Stats:
    """``StatsAccumulator`` of lib/pivotTable/calculations.ts."""

    count: int = 0
    total: float = 0.0
    counta: int = 0
    unique: set[str] = field(default_factory=set)
    numbers: list[float] = field(default_factory=list)

    def add(self, value: Any) -> None:
        if value is None:
            return
        text: str = value_to_text(value).strip() if not isinstance(value, str) else value.strip()
        if text != "":
            self.counta += 1
            self.unique.add(text)
        number: float | None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            number = float(value)
        else:
            number = js_parse_float(re.sub(r"[$,]", "", text))
        if number is not None and not math.isnan(number):
            self.count += 1
            self.total += number
            self.numbers.append(number)

    def merged(self, other: "Stats") -> None:
        self.count += other.count
        self.total += other.total
        self.counta += other.counta
        self.unique |= other.unique
        self.numbers.extend(other.numbers)

    def result(self, kind: str) -> float | int | str:
        values = self.numbers
        if kind in ("COUNT", "COUNTA"):
            return self.counta
        if kind == "COUNTUNIQUE":
            return len(self.unique)
        if kind == "AVERAGE":
            return self.total / self.count if self.count else 0
        if kind == "MAX":
            return max(values) if values else 0
        if kind == "MIN":
            return min(values) if values else 0
        if kind == "MEDIAN":
            if not values:
                return 0
            ordered = sorted(values)
            mid = len(ordered) // 2
            return (ordered[mid - 1] + ordered[mid]) / 2 if len(ordered) % 2 == 0 else ordered[mid]
        if kind == "PRODUCT":
            return math.prod(values) if values else 0
        if kind in ("VAR", "VARP", "STDEV", "STDEVP"):
            population: bool = kind.endswith("P")
            if not values:
                return 0
            if not population and len(values) == 1:
                return "#DIV/0!"
            mean = sum(values) / len(values)
            variance = sum((v - mean) ** 2 for v in values) / (len(values) if population else len(values) - 1)
            return math.sqrt(variance) if kind.startswith("STDEV") else variance
        return self.total


def _display(cell: Cell | None) -> str:
    """``getCellDisplayValue``: the formatted text of a cell, else its value as text."""
    return "" if cell is None else cell.display_text()


def _value(cell: Cell | None) -> Any:
    """``getCellValue``: the value to summarise (booleans count as 1 / 0)."""
    if cell is None:
        return None
    value: Any = cell.calc_value() if cell.f else cell.v
    if isinstance(value, FormulaError):
        return value.code
    if isinstance(value, bool):
        return 1 if value else 0
    return value


def _natural(a: str, b: str) -> int:
    """``localeCompare(..., {numeric: true, sensitivity: 'base'})``, closely enough for labels."""
    left = re.findall(r"\d+|\D+", a.lower())
    right = re.findall(r"\d+|\D+", b.lower())
    for x, y in zip(left, right):
        if x.isdigit() and y.isdigit():
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif x != y:
            return -1 if x < y else 1
    return (len(left) > len(right)) - (len(left) < len(right))


def _ordered(keys: list[tuple[str, ...]], fields: list[dict[str, Any]]) -> list[tuple[str, ...]]:
    if not fields:
        return keys

    def compare(a: tuple[str, ...], b: tuple[str, ...]) -> int:
        for level, fld in enumerate(fields):
            cmp = _natural(a[level] if level < len(a) else "", b[level] if level < len(b) else "")
            if cmp:
                return cmp if (fld.get("sortOrder") or "asc") == "asc" else -cmp
        return 0

    return sorted(keys, key=cmp_to_key(compare))


def value_label(values: list[dict[str, Any]], position: int) -> str:
    """``getValueFieldDisplayName``: 'SUM of Revenue', with 2, 3... for repeats."""
    fld = values[position]
    if fld.get("customName"):
        return str(fld["customName"])
    kind: str = fld.get("sumtype") or "SUM"
    repeats = sum(1 for other in values[:position]
                  if other.get("index") == fld.get("index") and (other.get("sumtype") or "SUM") == kind)
    return f"{kind} of {fld.get('name')}" + (str(repeats + 1) if repeats else "")


def _number(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        rounded = float(f"{value:.12g}")
        return int(rounded) if rounded == int(rounded) and abs(rounded) < 1e15 else rounded
    return value


def calculate(
    get: Getter, rect: Rect, config: dict[str, Any], slicers: list[tuple[int, list[str]]] | None = None,
) -> dict[str, Any]:
    """Group and summarise the source rows of ``rect`` as the PivotTable's ``config`` says."""
    zones: dict[str, list[dict[str, Any]]] = {
        zone: list(config.get(zone) or []) for zone in ("filters", "rows", "columns", "values")
    }
    header_row: int = rect.start_row
    for row in range(rect.start_row, rect.end_row + 1):
        if any((cell := get(row, col)) is not None and cell.v is not None for col in range(rect.start_col, rect.end_col + 1)):
            header_row = row
            break
    source_rows: int = max(0, rect.end_row - header_row)
    out: dict[str, Any] = {"source_rows": source_rows, "rows_included": 0, "header": [], "table": []}
    if not (zones["rows"] or zones["columns"] or zones["values"]):
        return out

    def passes(row: int) -> bool:
        for fld in [*zones["filters"], *zones["rows"]]:
            chosen = fld.get("selectedValues")
            if chosen and _display(get(row, rect.start_col + int(fld["index"]))) not in chosen:
                return False
        for column_index, chosen in slicers or []:
            if _display(get(row, rect.start_col + column_index)) not in chosen:
                return False
        return True

    row_keys: list[tuple[str, ...]] = []
    col_keys: list[tuple[str, ...]] = []
    data: dict[tuple[tuple[str, ...], tuple[str, ...]], list[Stats]] = {}
    included: int = 0
    for row in range(header_row + 1, rect.end_row + 1):
        if not passes(row):
            continue
        included += 1
        row_key = tuple(_display(get(row, rect.start_col + int(f["index"]))) for f in zones["rows"])
        col_key = tuple(_display(get(row, rect.start_col + int(f["index"]))) for f in zones["columns"])
        if row_key not in row_keys:
            row_keys.append(row_key)
        if col_key not in col_keys:
            col_keys.append(col_key)
        stats = data.setdefault((row_key, col_key), [Stats() for _ in zones["values"]])
        for position, fld in enumerate(zones["values"]):
            stats[position].add(_value(get(row, rect.start_col + int(fld["index"]))))
    out["rows_included"] = included

    values = zones["values"]

    def summed(pairs: list[tuple[tuple[str, ...], tuple[str, ...]]]) -> list[Any]:
        """One result per value field over several (row key, column key) groups."""
        results: list[Any] = []
        for position, fld in enumerate(values):
            merged = Stats()
            found: bool = False
            for pair in pairs:
                if pair in data:
                    merged.merged(data[pair][position])
                    found = True
            results.append(_number(merged.result(fld.get("sumtype") or "SUM")) if found else None)
        return results

    first = zones["rows"][0] if zones["rows"] else None
    by_value: Any = first.get("sortByValue") if first else None
    target = next((p for p, v in enumerate(values) if isinstance(by_value, dict)
                   and v.get("instanceId") == by_value.get("valueFieldInstanceId")), None)
    if target is not None:
        totals: dict[str, float] = {}
        for outer in {key[0] if key else "" for key in row_keys}:
            result = summed([(rk, ck) for rk in row_keys if (rk[0] if rk else "") == outer for ck in col_keys])[target]
            totals[outer] = float(result) if isinstance(result, (int, float)) else 0.0
        descending: bool = by_value.get("order") != "asc"
        row_keys = sorted(row_keys, key=lambda key: totals.get(key[0] if key else "", 0.0), reverse=descending)
    else:
        row_keys = _ordered(row_keys, zones["rows"])
    col_keys = _ordered(col_keys, zones["columns"])

    labels: list[str] = [value_label(values, position) for position in range(len(values))]
    with_columns: bool = bool(zones["columns"])
    header: list[str] = [str(f.get("name")) for f in zones["rows"]] or (["Values"] if not with_columns else [])
    spans: list[tuple[str, ...] | None] = list(col_keys) if with_columns else [None]
    for span in spans:
        prefix: str = " / ".join(span) if span is not None else ""
        if values:
            header.extend((f"{prefix} - {label}" if prefix and len(values) > 1 else (prefix or label)) for label in labels)
        elif prefix:
            header.append(prefix)
    if with_columns and values:
        header.extend(f"Grand Total - {label}" if len(values) > 1 else "Grand Total" for label in labels)

    def line(lead: list[Any], keys: list[tuple[str, ...]]) -> list[Any]:
        cells: list[Any] = list(lead)
        for span in spans:
            if values:
                cells.extend(summed([(rk, span if span is not None else ()) for rk in keys]))
            elif span is not None:
                cells.append(None)
        if with_columns and values:
            cells.extend(summed([(rk, ck) for rk in keys for ck in col_keys]))
        return cells

    table: list[list[Any]] = []
    lead_width: int = len(zones["rows"]) or (0 if with_columns else 1)
    if zones["rows"]:
        table.extend(line(list(key), [key]) for key in row_keys)
    if values:
        lead: list[Any] = ["Grand Total"] + [None] * (lead_width - 1) if lead_width else []
        table.append(line(lead, row_keys or [()]))
    out.update({"header": header, "table": table, "row_groups": len(row_keys) if zones["rows"] else 0,
                "column_groups": len(col_keys) if with_columns else 0})
    return out
