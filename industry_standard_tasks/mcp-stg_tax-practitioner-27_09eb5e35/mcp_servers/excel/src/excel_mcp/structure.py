"""Structural sheet edits shared by several tools: inserting rows and columns.

The UI performs an insert entirely in the browser store - it shifts the ``cellData``
keys, rewrites formula references in every sheet, shifts the row/column configs and the
table ranges - and then its backend sync saves the difference: ``POST /api/cells/batch``
(``set`` at the new positions, ``delete`` at the vacated ones), ``PATCH /api/sheets/{id}``
for the metadata JSON and ``PATCH .../rows|cols/{n}`` for sizes. These helpers do the same.

The backend also exposes ``POST /api/sheets/{id}/rows/insert`` and ``.../cols/insert``,
but the frontend never calls them and at this commit they fail with a UNIQUE-constraint
500 as soon as two cells of one column sit in adjacent rows, so they are not used.
"""

from __future__ import annotations

from typing import Any

from excel_mcp.a1 import Rect, col_letter
from excel_mcp.formula import rewrite_for_insert
from excel_mcp.model import DEFAULT_COL_WIDTH, DEFAULT_ROW_HEIGHT, SheetModel
from excel_mcp.tablestyle import apply_table_style, find_table_style_by_id, hidden_filter_rows


def _shift_anchor(slicer: dict[str, Any], axis: str, at: int, count: int) -> None:
    anchor = slicer.get("cellAnchor")
    if not isinstance(anchor, dict):
        return
    for corner in ("topLeft", "bottomRight"):
        point = anchor.get(corner)
        if isinstance(point, dict) and isinstance(point.get(axis), int) and point[axis] >= at:
            point[axis] += count


async def _rewrite_workbook_formulas(target: SheetModel, axis: str, at: int, count: int) -> int:
    """Shift references in every sheet of the workbook (the store's ``applyStructuralOp``)."""
    workbook = await target.workbook()
    changed: int = 0
    for sheet in workbook["sheets"]:
        model: SheetModel = target if sheet["id"] == target.id else await SheetModel.load(sheet["id"], sheet)
        for key, cell in model.cells.items():
            if cell.f and cell.f.startswith("="):
                rewritten: str = rewrite_for_insert(cell.f, model.name, target.name, axis, at, count)
                if rewritten != cell.f:
                    cell.f = rewritten
                    model.dirty.add(key)
                    changed += 1
        if model is not target and model.dirty:
            await model.flush_cells(recalc=False)
    return changed


def _shift_sizes(model: SheetModel, axis: str, at: int, count: int) -> None:
    """Shift row/column sizes and hidden flags; rows/columns left behind get the default size."""
    rows: bool = axis == "row"
    key: str = "rowConfigs" if rows else "columnConfigs"
    size_key: str = "height" if rows else "width"
    default: int = DEFAULT_ROW_HEIGHT if rows else DEFAULT_COL_WIDTH
    stored: dict[int, dict[str, Any]] = model.row_meta if rows else model.col_meta
    setter = model.set_row_config if rows else model.set_col_config
    getter = model.row_config if rows else model.col_config
    indexes: set[int] = {int(k) for k in (model.meta.get(key) or {})} | set(stored)
    old: dict[int, dict[str, Any]] = {}
    for index in sorted(i for i in indexes if i >= at):
        cfg: dict[str, Any] = getter(index)
        if (stored.get(index) or {}).get("is_hidden"):
            cfg["hidden"] = True
        old[index] = cfg
    configs: dict[str, Any] = {k: v for k, v in (model.meta.get(key) or {}).items() if int(k) < at}
    model.meta[key] = configs
    for index in old:
        if rows:
            model.row_meta.pop(index, None)
        else:
            model.col_meta.pop(index, None)
    moved: set[int] = set()
    for index, cfg in old.items():
        target: dict[str, Any] = dict(cfg)
        target.setdefault(size_key, default)
        if "hidden" not in target and index + count in old and old[index + count].get("hidden"):
            target["hidden"] = False
        setter(index + count, **target)
        moved.add(index + count)
    for index in list(old) + list(range(at, at + count)):
        if index not in moved:
            reset: dict[str, Any] = {size_key: default}
            if index in old and old[index].get("hidden"):
                reset["hidden"] = False
            setter(index, **reset)
            moved.add(index)


async def insert_rows(sheet_id: str, at: int, count: int) -> dict[str, Any]:
    """Insert ``count`` blank rows above 0-based row ``at``; returns a summary."""
    model = await SheetModel.load(sheet_id)
    model.ensure_editable()
    model.remap_cells(lambda row, col: (row + count if row >= at else row, col))
    _shift_sizes(model, "row", at, count)
    restyle: list[dict[str, Any]] = []
    for table in model.meta.get("tables") or []:
        rect = model.table_rect(table)
        if at <= rect.start_row:
            table["range"] = Rect(rect.start_row + count, rect.end_row + count, rect.start_col, rect.end_col).a1_range()
        elif at <= rect.end_row:
            table["range"] = Rect(rect.start_row, rect.end_row + count, rect.start_col, rect.end_col).a1_range()
            restyle.append(table)
    for slicer in model.meta.get("slicers") or []:
        _shift_anchor(slicer, "row", at, count)
    formulas: int = await _rewrite_workbook_formulas(model, "row", at, count)
    for table in restyle:
        apply_table_style(
            model, find_table_style_by_id(table.get("styleId")), model.table_rect(table),
            table.get("tableStyleOptions"), hidden_rows=hidden_filter_rows(model),
        )
    moved: int = len(model.dirty)
    await model.flush_cells(recalc=False)
    await model.save_metadata()
    return {
        "sheet_id": sheet_id, "inserted_at_row": at + 1, "count": count,
        "cells_rewritten": moved, "formulas_adjusted": formulas,
        "tables": [{"name": t["name"], "range": t["range"]} for t in model.meta.get("tables") or []],
    }


async def insert_columns(sheet_id: str, at: int, count: int) -> dict[str, Any]:
    """Insert ``count`` blank columns left of 0-based column ``at``; returns a summary."""
    model = await SheetModel.load(sheet_id)
    model.ensure_editable()
    model.remap_cells(lambda row, col: (row, col + count if col >= at else col))
    _shift_sizes(model, "col", at, count)
    restyle: list[dict[str, Any]] = []
    for table in model.meta.get("tables") or []:
        rect = model.table_rect(table)
        if at <= rect.start_col:
            table["range"] = Rect(rect.start_row, rect.end_row, rect.start_col + count, rect.end_col + count).a1_range()
        elif at <= rect.end_col:
            table["range"] = Rect(rect.start_row, rect.end_row, rect.start_col, rect.end_col + count).a1_range()
            restyle.append(table)
    for slicer in model.meta.get("slicers") or []:
        _shift_anchor(slicer, "col", at, count)
    formulas: int = await _rewrite_workbook_formulas(model, "col", at, count)
    for table in restyle:
        rect = model.table_rect(table)
        for col in range(at, at + count):
            if model.is_empty(rect.start_row, col):
                header = model.touch(rect.start_row, col)
                header.v = f"Column{col - rect.start_col + 1}"
        apply_table_style(
            model, find_table_style_by_id(table.get("styleId")), rect,
            table.get("tableStyleOptions"), hidden_rows=hidden_filter_rows(model),
        )
    moved: int = len(model.dirty)
    await model.flush_cells(recalc=False)
    await model.save_metadata()
    return {
        "sheet_id": sheet_id, "inserted_at_column": col_letter(at), "count": count,
        "cells_rewritten": moved, "formulas_adjusted": formulas,
        "tables": [{"name": t["name"], "range": t["range"]} for t in model.meta.get("tables") or []],
    }
