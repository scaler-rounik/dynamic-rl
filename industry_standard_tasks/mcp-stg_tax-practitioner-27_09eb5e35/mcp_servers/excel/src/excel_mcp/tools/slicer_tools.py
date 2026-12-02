"""Slicers: floating filter widgets linked to a table or a PivotTable."""

from __future__ import annotations

import math
import random
import time
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp.a1 import Rect, try_parse_range
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import INITIAL_COLS, INITIAL_ROWS, SheetModel
from excel_mcp.tablestyle import resolve_style
from excel_mcp.tools._common import additive, destructive
from excel_mcp.tools.pivot_tools import _source_model

_BASE36: str = "0123456789abcdefghijklmnopqrstuvwxyz"
SCROLLBAR_GUTTER: int = 6
MoveMode = Literal["moveAndSize", "moveNoSize", "dontMove"]


def _find_at(position: float, size_of: Any, count: int) -> tuple[int, float]:
    accum: float = 0.0
    for index in range(count):
        size: float = size_of(index)
        if size > 0 and accum + size > position:
            return index, position - accum
        accum += size
    return max(0, count - 1), 0


def compute_cell_anchor(model: SheetModel, position: dict[str, Any]) -> dict[str, Any]:
    """Port of ``computeCellAnchor`` (``lib/slicerAnchorUtils.ts``)."""
    max_col: int = model.extent()[1] + 1
    col_count: int = max(1000, max_col) if max_col else INITIAL_COLS
    row_count: int = INITIAL_ROWS

    def clean(value: float) -> float | int:
        return int(value) if float(value).is_integer() else value

    tl_col, tl_x = _find_at(position["x"], model.col_width, col_count)
    tl_row, tl_y = _find_at(position["y"], model.row_height, row_count)
    br_col, br_x = _find_at(position["x"] + position["width"], model.col_width, col_count)
    br_row, br_y = _find_at(position["y"] + position["height"], model.row_height, row_count)
    return {
        "topLeft": {"col": tl_col, "xOffset": clean(tl_x), "row": tl_row, "yOffset": clean(tl_y)},
        "bottomRight": {"col": br_col, "xOffset": clean(br_x), "row": br_row, "yOffset": clean(br_y)},
    }


def _header_columns(source: SheetModel, rect: Rect) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for col in range(rect.start_col, rect.end_col + 1):
        cell = source.get(rect.start_row, col)
        name: str = (cell.display_text() if cell else "") or f"Column{col - rect.start_col + 1}"
        out.append((name, col))
    return out


async def slicer_values(model: SheetModel, slicer: dict[str, Any]) -> list[str]:
    """The items a slicer lists (``getUniqueValuesForSlicer``), sorted ascending."""
    source: SheetModel = model
    rect: Rect | None = None
    if slicer.get("pivotTableName"):
        pivot = next((p for p in model.meta.get("pivotTables") or []
                      if p.get("name") == slicer["pivotTableName"]), None)
        if pivot is None:
            return []
        rect = try_parse_range(str(pivot.get("sourceRange") or ""))
        source = await _source_model(model, pivot)
    else:
        table = next((t for t in model.meta.get("tables") or [] if t.get("name") == slicer.get("tableName")), None)
        if table is not None:
            rect = try_parse_range(str(table.get("range") or ""))
    if rect is None:
        return []
    values: set[str] = set()
    for row in range(rect.start_row + 1, rect.end_row + 1):
        cell = source.get(row, int(slicer.get("columnIndex") or 0))
        values.add(cell.display_text() if cell else "")
    return sorted(values)


def _apply_table_filter(model: SheetModel, slicer: dict[str, Any], selected: list[str]) -> None:
    """Mirror ``applyFilter`` / ``clearColumnFilter`` for a table slicer's column."""
    table = next((t for t in model.meta.get("tables") or [] if t.get("name") == slicer.get("tableName")), None)
    rect = try_parse_range(str(table.get("range") or "")) if table else None
    if rect is None:
        return
    col: int = int(slicer.get("columnIndex") or 0)
    state: dict[str, Any] = dict(model.meta.get("filterState") or {})
    criteria: dict[str, Any] = dict(state.get("criteria") or {})
    if selected:
        criteria[str(col)] = {
            "colId": col,
            "filters": {"filters": [v for v in selected if v != ""], "blank": "" in selected},
        }
    else:
        criteria.pop(str(col), None)
    hidden: set[int] = {int(r) for r in state.get("hiddenRows") or [] if not rect.start_row <= int(r) <= rect.end_row}
    for row in range(rect.start_row + 1, rect.end_row + 1):
        for key, rule in criteria.items():
            cell = model.get(row, int(key))
            text: str = cell.display_text() if cell else ""
            allowed = (rule.get("filters") or {}).get("filters") or []
            blank_ok: bool = bool((rule.get("filters") or {}).get("blank"))
            if not ((text == "" and blank_ok) or text in allowed):
                hidden.add(row)
                break
    model.meta["filterState"] = {
        "range": state.get("range") or rect.as_selection(), "criteria": criteria, "hiddenRows": sorted(hidden),
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=additive("Insert Slicer"))
    async def insert_slicer(
        sheet_id: str,
        columns: list[str],
        table_name: str | None = None,
        pivot_table_name: str | None = None,
    ) -> dict[str, Any]:
        """Insert one slicer per chosen column for a table or a PivotTable (Insert > Slicer).

        Pass exactly one of `table_name` or `pivot_table_name` (both must be on `sheet_id`).
        `columns` are header names: the table's column headers, or the PivotTable's source
        data columns. Each slicer is a floating widget (180 x 250 px, placed side by side)
        with nothing selected, which means no filter. Returns the new slicer ids and the
        values each one lists.
        """
        if bool(table_name) == bool(pivot_table_name):
            raise ExcelToolError("Pass exactly one of table_name or pivot_table_name.")
        if not columns:
            raise ExcelToolError("columns: list at least one column header.")
        model = await SheetModel.load(sheet_id)
        link: dict[str, str]
        if table_name:
            table = model.find_table(table_name)
            available = _header_columns(model, model.table_rect(table))
            link = {"tableName": str(table["name"])}
        else:
            pivot = model.find_pivot(pivot_table_name or "")
            rect = try_parse_range(str(pivot.get("sourceRange") or ""))
            if rect is None:
                raise ExcelToolError(f"PivotTable '{pivot.get('name')}' has no readable source range.")
            available = _header_columns(await _source_model(model, pivot), rect)
            link = {"pivotTableName": str(pivot["name"])}
        lookup = {name.strip().lower(): (name, col) for name, col in available}
        created: list[dict[str, Any]] = []
        offset: int = 0
        for wanted in columns:
            hit = lookup.get(str(wanted).strip().lower())
            if hit is None:
                raise ExcelToolError(
                    f"columns: '{wanted}' is not a column here (columns: {', '.join(n for n, _ in available)})."
                )
            position = {"x": 600 + offset, "y": 100, "width": 180, "height": 250}
            slicer: dict[str, Any] = {
                "id": f"slicer-{int(time.time() * 1000)}-{''.join(random.choice(_BASE36) for _ in range(9))}",
                **link, "columnName": hit[0], "columnIndex": hit[1], "position": position,
                "selectedValues": [],
            }
            slicer["cellAnchor"] = compute_cell_anchor(model, position)
            model.items("slicers").append(slicer)
            created.append(slicer)
            offset += 200
        await model.save_metadata()
        return {
            "sheet_id": sheet_id,
            "slicers": [
                {"slicer_id": s["id"], "column": s["columnName"], "values": await slicer_values(model, s),
                 **{k: v for k, v in link.items()}}
                for s in created
            ],
        }

    @mcp.tool(annotations=destructive("Set Slicer Selection"))
    async def set_slicer_selection(sheet_id: str, slicer_id: str, selected_values: list[str]) -> dict[str, Any]:
        """Filter with a slicer: choose which of its values are selected (clicking slicer buttons).

        `selected_values` replaces the slicer's selection; only rows with those values stay
        visible in the connected table or PivotTable. Pass [] to clear the filter (all
        values shown). Values must be items the slicer lists. Other slicers on the same
        column, the table's column filter and the PivotTable's matching Filters field are
        kept in sync, as in the app.
        """
        model = await SheetModel.load(sheet_id)
        slicer = model.find_item("slicers", slicer_id, "slicer_id", "slicer")
        available = await slicer_values(model, slicer)
        lookup = {v.lower(): v for v in available}
        chosen: list[str] = []
        for value in selected_values:
            key: str = str(value).strip().lower()
            if key not in lookup:
                raise ExcelToolError(
                    f"selected_values: '{value}' is not an item of this slicer "
                    f"(items: {', '.join(available[:40]) or 'none'})."
                )
            if lookup[key] not in chosen:
                chosen.append(lookup[key])
        for other in model.meta.get("slicers") or []:
            same_source = (
                (slicer.get("pivotTableName") and other.get("pivotTableName") == slicer.get("pivotTableName"))
                or (slicer.get("tableName") and other.get("tableName") == slicer.get("tableName"))
            )
            if other is slicer or (same_source and other.get("columnIndex") == slicer.get("columnIndex")):
                other["selectedValues"] = list(chosen)
        if slicer.get("tableName"):
            _apply_table_filter(model, slicer, chosen)
        elif slicer.get("pivotTableName"):
            pivot = next((p for p in model.meta.get("pivotTables") or []
                          if p.get("name") == slicer["pivotTableName"]), None)
            for fld in ((pivot or {}).get("config") or {}).get("filters") or []:
                if fld.get("index") == slicer.get("columnIndex"):
                    if chosen:
                        fld["selectedValues"] = list(chosen)
                    else:
                        fld.pop("selectedValues", None)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "slicer_id": slicer_id, "selected_values": chosen,
                "filter_cleared": not chosen, "items": available}

    @mcp.tool(annotations=destructive("Delete Slicer"))
    async def delete_slicer(sheet_id: str, slicer_id: str) -> dict[str, Any]:
        """Remove a slicer from its sheet (slicer context menu > Delete)."""
        model = await SheetModel.load(sheet_id)
        slicer = model.find_item("slicers", slicer_id, "slicer_id", "slicer")
        model.meta["slicers"] = [s for s in model.meta.get("slicers") or [] if s is not slicer]
        await model.save_metadata()
        return {"sheet_id": sheet_id, "deleted": slicer_id, "remaining_slicers": len(model.meta["slicers"])}

    @mcp.tool(annotations=destructive("Update Slicer"))
    async def update_slicer(
        sheet_id: str,
        slicer_id: str,
        title: str | None = None,
        button_width: float | None = None,
        button_height: float | None = None,
        buttons_per_row: int | None = None,
        style: str | None = None,
        move_mode: MoveMode | None = None,
    ) -> dict[str, Any]:
        """Change a slicer's settings (the Slicer Settings panel and Slicer Styles gallery).

        Pass only what should change:
        - `title`: the text shown in the slicer's header bar.
        - `button_width`, `button_height`: button size in inches (width 0.06-50, height
          0.06-10). Changing the width resizes the slicer to fit, as in the app.
        - `buttons_per_row`: number of button columns (1-20); the button width is adjusted
          to fit the slicer's current width, unless `button_width` is also given.
        - `style`: a slicer style - 'SlicerStyleLight1'..'SlicerStyleLight8',
          'SlicerStyleDark1'..'SlicerStyleDark6' ('Light 3', 'Slicer Style Dark 2' also work).
        - `move_mode`: 'moveAndSize' (move and size with cells), 'moveNoSize' (move but
          don't size with cells) or 'dontMove' (don't move or size with cells).
        """
        if all(v is None for v in (title, button_width, button_height, buttons_per_row, style, move_mode)):
            raise ExcelToolError("Pass at least one setting to change.")
        if button_width is not None and not 0.06 <= button_width <= 50:
            raise ExcelToolError("button_width: must be between 0.06 and 50 inches.")
        if button_height is not None and not 0.06 <= button_height <= 10:
            raise ExcelToolError("button_height: must be between 0.06 and 10 inches.")
        if buttons_per_row is not None and not 1 <= buttons_per_row <= 20:
            raise ExcelToolError("buttons_per_row: must be between 1 and 20.")
        chosen_style = resolve_style("slicer", style) if style is not None else None
        model = await SheetModel.load(sheet_id)
        slicer = model.find_item("slicers", slicer_id, "slicer_id", "slicer")
        reanchor: bool = False
        if title is not None:
            slicer["title"] = title
        if button_height is not None:
            slicer["buttonHeight"] = button_height
        if buttons_per_row is not None:
            per_row: int = int(buttons_per_row)
            slicer["buttonsPerRow"] = per_row
            if button_width is None:
                gaps: int = max(0, per_row - 1) * 2
                available: float = float(slicer["position"]["width"]) - 2 - 8 - gaps - SCROLLBAR_GUTTER
                px: int = max(1, math.floor(available / per_row))
                slicer["buttonWidth"] = min(50.0, max(0.06, round(px / 96 * 100) / 100))
        if button_width is not None:
            per_row = int(slicer.get("buttonsPerRow") or 1)
            raw_px: float = per_row * round(button_width * 96) + max(0, per_row - 1) * 2 + 8 + 2 + SCROLLBAR_GUTTER
            inches: float = min(50.0, max(0.1, round(raw_px / 96 * 100) / 100))
            slicer["buttonWidth"] = button_width
            slicer["position"] = {**slicer["position"], "width": round(inches * 96)}
            reanchor = True
        if chosen_style is not None:
            slicer["styleId"] = chosen_style["id"]
        if move_mode is not None:
            slicer["moveMode"] = move_mode
            reanchor = True
        if reanchor:
            slicer["cellAnchor"] = compute_cell_anchor(model, slicer["position"])
        await model.save_metadata()
        return {"sheet_id": sheet_id, "slicer": slicer}
