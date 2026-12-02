"""Committing typed input to a cell the way the grid does (``setCellInput``)."""

from __future__ import annotations

from typing import Any

from excel_mcp.a1 import cell_a1
from excel_mcp.cellcodec import Cell, ParsedInput, parse_input, value_to_text
from excel_mcp.errors import ExcelToolError
from excel_mcp.formula import FormulaSyntaxError, UnsupportedFormula
from excel_mcp.model import SheetModel, stored_formula_value
from excel_mcp.validation import enforce


class NeedsComputedValue(ExcelToolError):
    """A formula whose result this server cannot work out, entered without a computed value.

    The message is the one for a single-cell tool (``set_cell_formula``); a block tool reads
    ``cell`` and ``reason`` to report every such cell of the block at once.
    """

    def __init__(self, cell: str, reason: str, message: str) -> None:
        self.cell: str = cell
        self.reason: str = reason
        super().__init__(message)


def merge_root(model: SheetModel, row: int, col: int) -> tuple[int, int]:
    """Typing into a merged child cell edits the merge's top-left cell."""
    cell = model.get(row, col)
    info: Any = cell.fmt.get("merge_info") if cell else None
    if isinstance(info, dict) and info.get("r") is not None and info.get("c") is not None:
        return int(info["r"]), int(info["c"])
    return row, col


def _default_header_name(model: SheetModel, row: int, col: int) -> str | None:
    """An emptied table-header cell gets the next free ``Column<N>`` name."""
    for table in model.meta.get("tables") or []:
        rect = model.table_rect(table)
        if row == rect.start_row and rect.start_col <= col <= rect.end_col:
            taken: set[str] = set()
            for c in range(rect.start_col, rect.end_col + 1):
                if c != col and not model.is_empty(row, c):
                    taken.add(value_to_text(model.value(row, c)))
            n: int = col - rect.start_col + 1
            while f"Column{n}" in taken:
                n += 1
            return f"Column{n}"
    return None


async def commit_input(
    model: SheetModel,
    row: int,
    col: int,
    text: str,
    *,
    allow_invalid: bool = False,
    computed_value: Any = None,
    check_validation: bool = True,
) -> dict[str, Any]:
    """Apply typed ``text`` to one cell of ``model`` (not flushed yet)."""
    row, col = merge_root(model, row, col)
    note: str | None = None
    if check_validation:
        note = await enforce(model, row, col, text, allow_invalid)
    parsed: ParsedInput = parse_input(text)
    cell: Cell = model.touch(row, col)
    cell.display = None
    if parsed.f is not None:
        cell.f = parsed.f
        if cell.fmt.get("number_format") in ("Date", "Time"):
            for key in ("number_format", "date_format_pattern", "date_locale",
                        "time_format_pattern", "time_locale"):
                cell.fmt.pop(key, None)
        cell.v = None
        try:
            cell.v = stored_formula_value(await model.evaluate_formula(parsed.f, row, col))
            model.apply_result_format(cell)
        except UnsupportedFormula as exc:
            if computed_value is None:
                raise NeedsComputedValue(
                    cell_a1(row, col), f"uses {exc.name}()",
                    f"The formula in {cell_a1(row, col)} uses {exc.name}(), which this server cannot "
                    "evaluate, so it cannot store the computed result next to the formula. Pass "
                    "computed_value with the formula's result to store it as the cached value (the "
                    "app recalculates formulas when the workbook is opened).",
                ) from exc
            cell.v = parse_input(str(computed_value) if not isinstance(computed_value, bool)
                                 else ("TRUE" if computed_value else "FALSE")).v
        except FormulaSyntaxError as exc:
            if computed_value is None:
                raise NeedsComputedValue(
                    cell_a1(row, col), f"could not be parsed: {exc}",
                    f"formula: could not parse '{parsed.f}' ({exc}). Fix the formula, or pass "
                    "computed_value to store it as written with that cached result.",
                ) from exc
            cell.v = parse_input(str(computed_value) if not isinstance(computed_value, bool)
                                 else ("TRUE" if computed_value else "FALSE")).v
    else:
        cell.f = None
        cell.v = parsed.v
        if parsed.number_format is not None:
            cell.fmt["number_format"] = parsed.number_format
            cell.fmt["decimal_places"] = parsed.decimal_places
        if cell.v is None or (isinstance(cell.v, str) and cell.v.strip() == ""):
            default: str | None = _default_header_name(model, row, col)
            if default is not None:
                cell.v = default
    result: dict[str, Any] = {
        "cell": cell_a1(row, col), "value": cell.v, "formula": cell.f,
    }
    if note:
        result["validation_warning"] = note
    return result
