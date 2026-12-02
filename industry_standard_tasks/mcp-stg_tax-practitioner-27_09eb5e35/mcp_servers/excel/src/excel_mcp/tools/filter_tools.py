"""The sheet filter (Data > Filter): header drop-downs and the rows they hide.

The filter lives in the sheet's metadata JSON exactly as the browser saves it:
``isFilterEnabled`` plus ``filterState = {range, criteria, hiddenRows}`` where ``criteria`` is
keyed by the sheet column index and ``hiddenRows`` lists the rows the criteria leave out
(``hooks/useFilter.ts``: ``setFilterRange`` / ``applyFilter`` / ``calculateHiddenRows``).
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import evidence
from excel_mcp.a1 import Rect, col_letter, parse_range
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel
from excel_mcp.tools._common import column_arg, destructive


def _filter_rect(model: SheetModel) -> Rect | None:
    state: Any = model.meta.get("filterState")
    rng: Any = state.get("range") if isinstance(state, dict) else None
    if not isinstance(rng, dict) or not all(k in rng for k in ("startRow", "endRow", "startCol", "endCol")):
        return None
    return Rect(int(rng["startRow"]), int(rng["endRow"]), int(rng["startCol"]), int(rng["endCol"]))


def _text(model: SheetModel, row: int, col: int) -> str:
    cell = model.get(row, col)
    return cell.display_text() if cell else ""


def column_values(model: SheetModel, rect: Rect, col: int) -> list[str]:
    """Distinct display texts below the header, in sheet order ('' stands for blanks)."""
    seen: dict[str, None] = {}
    for row in range(rect.start_row + 1, rect.end_row + 1):
        seen.setdefault(_text(model, row, col), None)
    return list(seen)


def hidden_by_criteria(model: SheetModel, rect: Rect, criteria: dict[str, Any]) -> list[int]:
    """Port of ``calculateHiddenRows`` for value filters (the header row is never hidden)."""
    hidden: list[int] = []
    for row in range(rect.start_row + 1, rect.end_row + 1):
        for key, rule in criteria.items():
            col: int = int(key)
            if not rect.start_col <= col <= rect.end_col:
                continue
            values: Any = (rule or {}).get("filters")
            if not isinstance(values, dict):
                continue
            text: str = _text(model, row, col)
            if (text == "" and not values.get("blank")) or (text != "" and text not in (values.get("filters") or [])):
                hidden.append(row)
                break
    return hidden


def _summary(model: SheetModel) -> dict[str, Any]:
    view = evidence.filter_view(model.meta)
    return {"sheet_id": model.id, "filter": view or {"enabled": False, "range": None, "criteria": [],
                                                      "rows_hidden_by_filter": []}}


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=destructive("Set Filter"))
    async def set_filter(sheet_id: str, range: str | None = None, enabled: bool = True) -> dict[str, Any]:
        """Turn the sheet's filter on for a range, or off (Data > Filter).

        With `enabled` true, `range` is the data to filter including its header row, e.g.
        'A1:F40'; a single cell (or no range: the sheet's used range) expands to the block of
        data around it, as selecting one cell and clicking Filter does. The first row with
        content becomes the header row that gets the drop-down buttons. Existing column
        criteria are kept and no row is hidden until filter_column is used. With `enabled`
        false the filter and every criterion are removed and all rows show again. A table
        has its own filter buttons (set_table_style_options filter_button).
        """
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        previous: Any = model.meta.get("filterState")
        if not enabled:
            model.meta["filterState"] = {"range": None, "criteria": {}, "hiddenRows": []}
            model.meta["isFilterEnabled"] = False
            await model.save_metadata()
            return _summary(model)
        rect: Rect | None = parse_range(range) if range else model.used_range()
        if rect is None:
            raise ExcelToolError("range: the sheet is empty; enter the data (with a header row) before filtering it.")
        if rect.rows == 1 and rect.cols == 1:
            rect = model.expand_region(rect.start_row, rect.start_col)
        header: int = rect.start_row
        for row in _rows(rect):
            if any(not model.is_empty(row, col) for col in _cols(rect)):
                header = row
                break
        end: int = rect.end_row
        empty_run: int = 0
        row = max(header + 1, rect.end_row + 1)
        while empty_run < 10 and row < max(header + 1, rect.end_row + 1) + 10000:
            if any(not model.is_empty(row, col) for col in _cols(rect)):
                end, empty_run = row, 0
            else:
                empty_run += 1
            row += 1
        final = Rect(header, end, rect.start_col, rect.end_col)
        criteria: Any = previous.get("criteria") if isinstance(previous, dict) else {}
        model.meta["filterState"] = {"range": final.as_selection(), "criteria": criteria or {}, "hiddenRows": []}
        model.meta["isFilterEnabled"] = True
        await model.save_metadata()
        return {
            **_summary(model),
            "columns": [{"column": col_letter(col), "header": _text(model, final.start_row, col)} for col in _cols(final)],
        }

    @mcp.tool(annotations=destructive("Filter Column"))
    async def filter_column(
        sheet_id: str,
        column: str | int,
        values: list[str] | None = None,
        include_blanks: bool = False,
    ) -> dict[str, Any]:
        """Filter the sheet by one column's values (the header drop-down's checkboxes).

        `column` is a column letter ('C') or 1-based number inside the filter range (turn
        the filter on with set_filter first). `values` are the items to keep, written as
        the cells show them; rows whose cell in that column is not one of them are hidden.
        `include_blanks` also keeps rows where the cell is empty. Pass `values` null to
        clear this column's filter. Criteria on other columns stay and combine (a row must
        pass all of them). Returns the filter with the rows it now hides.
        """
        col: int = column_arg(column)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        rect = _filter_rect(model)
        if rect is None or not model.meta.get("isFilterEnabled"):
            raise ExcelToolError("This sheet has no filter. Turn it on with set_filter (give the data range) first.")
        if not rect.start_col <= col <= rect.end_col:
            raise ExcelToolError(
                f"column: {col_letter(col)} is outside the filter range "
                f"{rect.a1()} (columns {col_letter(rect.start_col)}-{col_letter(rect.end_col)})."
            )
        state: dict[str, Any] = dict(model.meta.get("filterState") or {})
        criteria: dict[str, Any] = dict(state.get("criteria") or {})
        if values is None and not include_blanks:
            criteria.pop(str(col), None)
        else:
            available = column_values(model, rect, col)
            lookup = {v.lower(): v for v in available if v != ""}
            chosen: list[str] = []
            for value in values or []:
                key: str = str(value).strip().lower()
                if key == "":
                    include_blanks = True
                    continue
                if key not in lookup:
                    shown = ", ".join(v for v in available[:40] if v != "") or "none"
                    raise ExcelToolError(
                        f"values: '{value}' is not a value of column {col_letter(col)} in the filter range "
                        f"(values there: {shown})."
                    )
                if lookup[key] not in chosen:
                    chosen.append(lookup[key])
            criteria[str(col)] = {"colId": col, "filters": {"filters": chosen, "blank": include_blanks}}
        model.meta["filterState"] = {
            "range": state.get("range"), "criteria": criteria,
            "hiddenRows": hidden_by_criteria(model, rect, criteria),
        }
        await model.save_metadata()
        return _summary(model)

    @mcp.tool(annotations=destructive("Clear Filters"))
    async def clear_filters(sheet_id: str) -> dict[str, Any]:
        """Remove every column criterion of the sheet's filter but keep the filter on (Data > Clear).

        All rows the filter was hiding show again; the header drop-downs stay.
        """
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        state: Any = model.meta.get("filterState")
        if not isinstance(state, dict) or not (state.get("range") or state.get("criteria")):
            raise ExcelToolError("This sheet has no filter to clear.")
        model.meta["filterState"] = {"range": state.get("range"), "criteria": {}, "hiddenRows": []}
        await model.save_metadata()
        return _summary(model)


def _cols(rect: Rect) -> range:
    return range(rect.start_col, rect.end_col + 1)


def _rows(rect: Rect) -> range:
    return range(rect.start_row, rect.end_row + 1)
