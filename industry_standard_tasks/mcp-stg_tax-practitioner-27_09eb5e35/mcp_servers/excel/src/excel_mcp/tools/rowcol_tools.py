"""Row and column operations: sizes, hide/unhide, insert."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import structure
from excel_mcp.a1 import col_letter
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import DEFAULT_ROW_HEIGHT, SheetModel
from excel_mcp.tools._common import column_arg, destructive, one_based

MIN_ROW_HEIGHT, MAX_ROW_HEIGHT = 4, 409      # DEFAULT_GRID_CONFIG
MIN_COL_WIDTH, MAX_COL_WIDTH = 20, 255
MAX_INSERT: int = 1000


def _row_span(start_row: int, end_row: int | None) -> tuple[int, int]:
    first: int = one_based(start_row, "start_row")
    last: int = one_based(end_row, "end_row") if end_row is not None else first
    if last < first:
        raise ExcelToolError("end_row: must be greater than or equal to start_row.")
    if last - first >= 5000:
        raise ExcelToolError("At most 5000 rows per call.")
    return first, last


def _clamp_note(what: str, asked: float, stored: int, low: int, high: int, plural: str) -> dict[str, Any]:
    """Reply fields for a size the app did not take as given."""
    return {
        f"requested_{what}": asked, "clamped": True,
        "note": f"The app keeps {plural} between {low} and {high} pixels; {asked:g} was stored as {stored}.",
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=destructive("Set Row Height"))
    async def set_row_height(sheet_id: str, row: int, height: int, end_row: int | None = None) -> dict[str, Any]:
        """Set the height of a row, in pixels (Home > Format > Row Height, or dragging the row edge).

        `row` is the 1-based row number; pass `end_row` to set a block of rows. The app
        keeps heights between 4 and 409 pixels: a value outside is stored as the nearest
        limit and the reply says so (`requested_height`, `clamped`). The default row
        height is 20. A cell's text does not make its row taller; use format_cells
        wrap_text and a height that fits the lines.
        """
        first, last = _row_span(row, end_row)
        if height <= 0:
            raise ExcelToolError("height: must be a positive number of pixels (4-409).")
        clamped: int = max(MIN_ROW_HEIGHT, min(MAX_ROW_HEIGHT, int(round(height))))
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        for index in range(first, last + 1):
            model.set_row_config(index, height=clamped)
        await model.save_metadata()
        out: dict[str, Any] = {
            "sheet_id": sheet_id, "rows": [first + 1] if first == last else [first + 1, last + 1],
            "row_range": f"{first + 1}:{last + 1}", "rows_set": last - first + 1, "height": clamped,
        }
        if clamped != height:
            out.update(_clamp_note("height", height, clamped, MIN_ROW_HEIGHT, MAX_ROW_HEIGHT, "row heights"))
        return out

    @mcp.tool(annotations=destructive("Set Column Width"))
    async def set_column_width(
        sheet_id: str, column: str | int, width: int, end_column: str | int | None = None,
    ) -> dict[str, Any]:
        """Set the width of a column, in pixels (Home > Format > Column Width, or dragging the edge).

        `column` is a column letter ('C') or a 1-based number (3); pass `end_column` to set
        several columns. The app keeps widths between 20 and 255 pixels: a value outside is
        stored as the nearest limit and the reply says so (`requested_width`, `clamped`), so
        255 is the widest a column can be - for longer text use format_cells wrap_text
        rather than a wider column. The default column width is 64.
        """
        first: int = column_arg(column)
        last: int = column_arg(end_column, "end_column") if end_column is not None else first
        if last < first:
            raise ExcelToolError("end_column: must not be left of column.")
        if width <= 0:
            raise ExcelToolError("width: must be a positive number of pixels (20-255).")
        clamped: int = max(MIN_COL_WIDTH, min(MAX_COL_WIDTH, int(round(width))))
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        for index in range(first, last + 1):
            model.set_col_config(index, width=clamped)
        await model.save_metadata()
        out: dict[str, Any] = {
            "sheet_id": sheet_id, "columns": [col_letter(index) for index in range(first, last + 1)],
            "column_range": f"{col_letter(first)}:{col_letter(last)}", "width": clamped,
        }
        if clamped != width:
            out.update(_clamp_note("width", width, clamped, MIN_COL_WIDTH, MAX_COL_WIDTH, "column widths"))
        return out

    @mcp.tool(annotations=destructive("Hide Rows"))
    async def hide_rows(sheet_id: str, start_row: int, end_row: int | None = None) -> dict[str, Any]:
        """Hide one or more rows (row header context menu > Hide).

        `start_row` / `end_row` are 1-based row numbers; `end_row` defaults to `start_row`.
        """
        first, last = _row_span(start_row, end_row)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        for index in range(first, last + 1):
            height: Any = model.row_config(index).get("height") or DEFAULT_ROW_HEIGHT
            model.set_row_config(index, height=height, hidden=True)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "hidden_rows": list(range(first + 1, last + 2))}

    @mcp.tool(annotations=destructive("Unhide Rows"))
    async def unhide_rows(sheet_id: str, start_row: int, end_row: int | None = None) -> dict[str, Any]:
        """Make hidden rows visible again (select around them > Unhide, or Format > Unhide Rows).

        Unhides every hidden row from `start_row` to `end_row` (1-based, inclusive;
        `end_row` defaults to `start_row`). Fails if none of those rows is hidden - read_cells
        and get_sheet list `hidden_rows`. Rows hidden by a filter are shown again with
        filter_column / clear_filters instead.
        """
        first, last = _row_span(start_row, end_row)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        configs: dict[str, Any] = model.meta.get("rowConfigs") or {}
        unhidden: list[int] = []
        for index in range(first, last + 1):
            in_meta: bool = bool((configs.get(str(index)) or {}).get("hidden"))
            in_table: bool = bool((model.row_meta.get(index) or {}).get("is_hidden"))
            if in_meta or in_table:
                model.set_row_config(index, hidden=False)
                unhidden.append(index + 1)
        if not unhidden:
            raise ExcelToolError(
                f"No hidden rows between row {first + 1} and row {last + 1} on sheet '{model.name}'."
            )
        await model.save_metadata()
        return {"sheet_id": sheet_id, "unhidden_rows": unhidden}

    @mcp.tool(annotations=destructive("Insert Rows"))
    async def insert_rows(sheet_id: str, at_row: int, count: int = 1) -> dict[str, Any]:
        """Insert blank rows, shifting existing rows down (Insert > Row Above / Insert Rows).

        The new rows are inserted above `at_row` (1-based), so the row that was `at_row`
        ends up at `at_row + count`. To insert below row N, pass `at_row = N + 1`. Cells,
        row heights, tables and formulas that reference the moved rows are shifted to
        match. `count` is 1-1000. Protected sheets cannot be edited.
        """
        at: int = one_based(at_row, "at_row")
        if not 1 <= count <= MAX_INSERT:
            raise ExcelToolError(f"count: must be between 1 and {MAX_INSERT}.")
        return await structure.insert_rows(sheet_id, at, count)

    @mcp.tool(annotations=destructive("Insert Columns"))
    async def insert_columns(sheet_id: str, at_column: str | int, count: int = 1) -> dict[str, Any]:
        """Insert blank columns, shifting existing columns right (Insert > Column Left / Insert Columns).

        The new columns are inserted to the left of `at_column` (a letter such as 'C' or a
        1-based number). To insert to the right of column X, pass the next column. Cells,
        column widths, tables and formulas that reference the moved columns are shifted to
        match. `count` is 1-1000. Protected sheets cannot be edited.
        """
        at: int = column_arg(at_column, "at_column")
        if not 1 <= count <= MAX_INSERT:
            raise ExcelToolError(f"count: must be between 1 and {MAX_INSERT}.")
        return await structure.insert_columns(sheet_id, at, count)
