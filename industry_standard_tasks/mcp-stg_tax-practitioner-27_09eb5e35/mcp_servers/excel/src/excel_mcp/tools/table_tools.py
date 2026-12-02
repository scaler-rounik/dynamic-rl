"""Formatted tables (Insert > Table and the Table Design tab)."""

from __future__ import annotations

import re
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp import structure
from excel_mcp.a1 import Rect, parse_range
from excel_mcp.cellcodec import value_to_text
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel
from excel_mcp.tablestyle import (
    DEFAULT_TABLE_STYLE_OPTIONS,
    OPTION_KEYS,
    apply_table_style,
    clear_table_cell,
    default_table_style,
    find_table_style_by_id,
    hidden_filter_rows,
    load_styles,
    resolve_style,
    tooltip_to_style_id,
)
from excel_mcp.tools._common import destructive, read_only, require_text


def set_filter(model: SheetModel, rect: Rect | None, enabled: bool) -> None:
    """``setFilterRange`` + ``setSheetFilterEnabled`` as stored in the metadata JSON."""
    previous: Any = model.meta.get("filterState")
    criteria: Any = previous.get("criteria") if isinstance(previous, dict) and rect is not None else {}
    model.meta["filterState"] = {
        "range": rect.as_selection() if rect is not None else None,
        "criteria": criteria or {}, "hiddenRows": [],
    }
    model.meta["isFilterEnabled"] = enabled


def remove_table_slicers(model: SheetModel, table_name: str) -> list[str]:
    slicers: list[dict[str, Any]] = model.meta.get("slicers") or []
    removed = [s["id"] for s in slicers if s.get("tableName") == table_name]
    if removed:
        model.meta["slicers"] = [s for s in slicers if s.get("tableName") != table_name]
    return removed


def table_info(model: SheetModel, table: dict[str, Any]) -> dict[str, Any]:
    rect = model.table_rect(table)
    return {
        "name": table.get("name"), "range": table.get("range"), "style_id": table.get("styleId"),
        "style_options": table.get("tableStyleOptions") or dict(DEFAULT_TABLE_STYLE_OPTIONS),
        "columns": [value_to_text(model.value(rect.start_row, c)) for c in range(rect.start_col, rect.end_col + 1)],
    }


def _options(table: dict[str, Any]) -> dict[str, Any]:
    return dict(table.get("tableStyleOptions") or DEFAULT_TABLE_STYLE_OPTIONS)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Sheet Objects"))
    async def list_sheet_objects(sheet_id: str) -> dict[str, Any]:
        """List everything placed on a sheet besides plain cells, with the ids/names other tools need.

        Returns the sheet's tables (name, range, style, options, column headers),
        PivotTables (name, source, location, fields in each zone, style), charts (id, type,
        title, data source, legend, orientation), slicers (id, linked table/PivotTable,
        column, selected values, style, layout) and shapes (id, type, name, text).
        """
        model = await SheetModel.load(sheet_id)
        meta = model.meta
        return {
            "sheet_id": sheet_id, "sheet_name": model.name,
            "tables": [table_info(model, t) for t in meta.get("tables") or []],
            "pivot_tables": meta.get("pivotTables") or [],
            "charts": [
                {k: c.get(k) for k in ("id", "type", "subType", "title", "showTitle", "showLegend",
                                       "legendStyle", "dataSource", "dataOrientation", "emptyCellMode",
                                       "position", "pivotTableName")
                 if c.get(k) is not None} | {"series": [s.get("name") for s in c.get("series") or []]}
                for c in meta.get("charts") or []
            ],
            "slicers": meta.get("slicers") or [],
            "shapes": [
                {k: s.get(k) for k in ("id", "name", "type", "text", "position", "fill") if s.get(k) is not None}
                for s in meta.get("shapes") or []
            ],
            "filter_enabled": bool(meta.get("isFilterEnabled")),
        }

    @mcp.tool(annotations=read_only("List Styles"))
    async def list_styles(kind: Literal["table", "pivot", "slicer"] | None = None) -> dict[str, Any]:
        """List the built-in style names for tables, PivotTables or slicers.

        `kind` is 'table', 'pivot' or 'slicer'; leave it out to get all three lists at once.
        Use these names with create_table, apply_table_style, set_pivot_table_style and
        update_slicer. Table and PivotTable styles are grouped Light / Medium / Dark
        (60 styles plus 'None'); slicer styles are Light 1-8 and Dark 1-6. The colour word in
        front of a name is this app's label ('Dark Teal, Table Style Medium 2'); the group
        and number alone ('Medium 2') select the same style.
        """
        def listing(one: str) -> dict[str, Any]:
            styles = load_styles(one)
            out: dict[str, Any] = {"kind": one}
            for group in ("light", "medium", "dark"):
                if group in styles:
                    out[group] = [
                        {"name": s["tooltip"], "id": s["id"]} if "id" in s else s["tooltip"]
                        for s in styles[group]
                    ]
            if one == "table":
                out["default"] = default_table_style()["tooltip"]
            if one == "pivot":
                out["default"] = styles["medium"][1]["tooltip"]
            return out

        if kind is not None:
            return listing(kind)
        return {"kinds": ["table", "pivot", "slicer"], **{one: listing(one) for one in ("table", "pivot", "slicer")}}

    @mcp.tool(annotations=destructive("Create Table"))
    async def create_table(
        sheet_id: str,
        range: str,
        has_headers: bool = True,
        style: str | None = None,
    ) -> dict[str, Any]:
        """Turn a data range into a formatted table (Insert > Table, or Home > Format as Table).

        The table is named "Table<N>" (next free number on the sheet), gets banded rows, a
        header row with filter buttons, and the cells are formatted with the style.
        - `range`: A1 range of the data, e.g. 'B2:E10' (a single cell expands to the data
          block around it). It must not overlap another table.
        - `has_headers`: true if the first row holds the column names (empty header cells
          are named Column1, Column2...). False adds a header row of Column1..N above the
          data (inserting a row at the top of the sheet when the data starts in row 1).
        - `style`: a table style name such as 'Orange, Table Style Medium 3', or just its
          group and number ('Medium 3'; see list_styles); omit for the default
          'Light Green, Table Style Light 21'. `style` in the reply is the app's name for it.
        Returns the table name and final range. As in the app, a new table is always named
        Table<N>: use rename_table to give it another name.

        A sheet has one filter. As in the app, creating a table puts that filter on the new
        table's range, so on a sheet that already has a table or a filtered range the
        filter moves here (`sheet_filter` in the reply says from where) and rows the filter
        was hiding are shown again. Every table keeps its own header filter buttons.
        """
        rect = parse_range(range)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        if rect.rows == 1 and rect.cols == 1:
            rect = model.expand_region(rect.start_row, rect.start_col)
        chosen: dict[str, str] = resolve_style("table", style) if style else default_table_style()
        for other in list(model.meta.get("tables") or []):
            other_rect = model.table_rect(other)
            if rect.overlaps(other_rect):
                has_data: bool = _rect_has_data(model, other_rect)
                if has_data:
                    raise ExcelToolError(
                        f"range: {rect.a1()} overlaps the existing table '{other.get('name')}' "
                        f"({other.get('range')}). A table cannot overlap another table."
                    )
                model.meta["tables"] = [t for t in model.meta["tables"] if t is not other]
        number: int = 0
        for existing in model.meta.get("tables") or []:
            match = re.fullmatch(r"Table(\d+)", str(existing.get("name", "")), re.IGNORECASE)
            if match:
                number = max(number, int(match.group(1)))
        name: str = f"Table{number + 1}"

        if not has_headers:
            if rect.start_row == 0:
                await model.save_metadata()
                await structure.insert_rows(sheet_id, 0, 1)
                model = await SheetModel.load(sheet_id)
                rect = Rect(0, rect.end_row + 1, rect.start_col, rect.end_col)
            else:
                rect = Rect(rect.start_row - 1, rect.end_row, rect.start_col, rect.end_col)
            for col in _cols(rect):
                header = model.touch(rect.start_row, col)
                header.v, header.f, header.display = f"Column{col - rect.start_col + 1}", None, None
        else:
            used = {value_to_text(model.value(rect.start_row, c)) for c in _cols(rect)
                    if not model.is_empty(rect.start_row, c)}
            for col in _cols(rect):
                if model.is_empty(rect.start_row, col):
                    n: int = 1
                    while f"Column{n}" in used:
                        n += 1
                    used.add(f"Column{n}")
                    header = model.touch(rect.start_row, col)
                    header.v, header.display = f"Column{n}", None

        table: dict[str, Any] = {
            "name": name, "range": rect.a1_range(), "styleId": chosen["tooltip"],
            "tableStyleOptions": dict(DEFAULT_TABLE_STYLE_OPTIONS),
        }
        model.items("tables").append(table)
        before: Any = model.meta.get("filterState")
        previous_range: Rect | None = None
        if isinstance(before, dict) and isinstance(before.get("range"), dict):
            try:
                previous_range = Rect(int(before["range"]["startRow"]), int(before["range"]["endRow"]),
                                      int(before["range"]["startCol"]), int(before["range"]["endCol"]))
            except (KeyError, TypeError, ValueError):
                previous_range = None
        were_hidden: int = len(before.get("hiddenRows") or []) if isinstance(before, dict) else 0
        set_filter(model, rect, True)
        apply_table_style(model, chosen, rect)
        await model.flush_cells()
        await model.save_metadata()
        out: dict[str, Any] = {"sheet_id": sheet_id, **table_info(model, table), "style": chosen["tooltip"]}
        if previous_range is not None and previous_range.a1_range() != rect.a1_range():
            out["sheet_filter"] = {
                "range": rect.a1_range(), "moved_from": previous_range.a1_range(),
                "note": "A sheet has one filter; as in the app it now covers this table. "
                        + (f"The {were_hidden} row(s) it was hiding are shown again. " if were_hidden else "")
                        + "A table that was there before keeps its header filter buttons.",
            }
        return out

    @mcp.tool(annotations=destructive("Rename Table"))
    async def rename_table(sheet_id: str, table_name: str, new_name: str) -> dict[str, Any]:
        """Rename a table (Table Design > Table Name).

        `new_name` must not be empty and must not be the name of another table on the sheet.
        As in the app, only the table itself is renamed: slicers that were inserted for it
        keep the old table name as their link (the result lists them); re-insert a slicer
        with insert_slicer if it should follow the renamed table.
        """
        name: str = require_text(new_name, "new_name", 255)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        if any(t is not table and str(t.get("name", "")).lower() == name.lower()
               for t in model.meta.get("tables") or []):
            raise ExcelToolError(f"new_name: another table on this sheet is already named '{name}'.")
        previous: str = str(table.get("name"))
        table["name"] = name
        await model.save_metadata()
        result: dict[str, Any] = {"sheet_id": sheet_id, "previous_name": previous, **table_info(model, table)}
        linked = [s.get("id") for s in model.meta.get("slicers") or []
                  if previous.lower() != name.lower() and str(s.get("tableName") or "").lower() == previous.lower()]
        if linked:
            result["slicers_still_linked_to_previous_name"] = linked
        return result

    @mcp.tool(name="apply_table_style", annotations=destructive("Apply Table Style"))
    async def apply_table_style_tool(sheet_id: str, table_name: str, style: str) -> dict[str, Any]:
        """Change a table's visual style (Table Design > Table Styles gallery).

        `style` is one of the 60 built-in styles, e.g. 'Orange, Table Style Medium 3',
        'TableStyleMedium3' or just 'Medium 3' (Light 1-21, Medium 1-28, Dark 1-11); see
        list_styles(kind='table'). The table's cells are re-formatted with the new colours,
        borders and banding; its style options are kept.
        """
        chosen = resolve_style("table", style)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        table["styleId"] = tooltip_to_style_id(chosen["tooltip"])
        apply_table_style(model, chosen, model.table_rect(table), table.get("tableStyleOptions"))
        await model.flush_cells(recalc=False)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "style": chosen["tooltip"], **table_info(model, table)}

    @mcp.tool(annotations=destructive("Set Table Style Options"))
    async def set_table_style_options(
        sheet_id: str,
        table_name: str,
        header_row: bool | None = None,
        total_row: bool | None = None,
        banded_rows: bool | None = None,
        first_column: bool | None = None,
        last_column: bool | None = None,
        banded_columns: bool | None = None,
        filter_button: bool | None = None,
    ) -> dict[str, Any]:
        """Turn table style options on or off (the Table Design > Table Style Options checkboxes).

        Pass only the options to change:
        - `header_row`: off removes the header row (its cells are cleared and the table
          range starts one row lower); on adds a header row of Column1..N above the table.
          Changing it sets `filter_button` to the same value, as the ribbon does.
        - `total_row`: on adds a "Total" row below the table with the sum of the last column;
          off clears that row.
        - `banded_rows`, `banded_columns`: alternating row / column shading.
        - `first_column`, `last_column`: bold first / last column.
        - `filter_button`: show the header filter buttons (only possible with a header row).
        The table's cells are re-formatted to match.
        """
        requested: dict[str, bool | None] = {
            "headerRow": header_row, "totalRow": total_row, "bandedRows": banded_rows,
            "firstColumn": first_column, "lastColumn": last_column,
            "bandedColumns": banded_columns, "filterButton": filter_button,
        }
        if all(v is None for v in requested.values()):
            raise ExcelToolError("Pass at least one option to change (e.g. total_row=true).")
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        style = find_table_style_by_id(table.get("styleId"))
        changed: list[str] = []
        for key in OPTION_KEYS:
            value = requested[key]
            if value is None:
                continue
            if _toggle_option(model, table, style, key, value):
                changed.append(key)
        await model.flush_cells()
        await model.save_metadata()
        return {"sheet_id": sheet_id, "changed": changed, **table_info(model, table)}

    @mcp.tool(annotations=destructive("Resize Table"))
    async def resize_table(sheet_id: str, table_name: str, new_range: str) -> dict[str, Any]:
        """Change the range a table covers (Table Design > Resize Table).

        `new_range` is the full new A1 range including the header row, e.g. 'B2:G15'. It
        must not overlap another table. Newly included header cells that are empty get
        automatic column names; cells that leave the table lose the table formatting but
        keep their values; the style is re-applied to the new range.
        """
        rect = parse_range(new_range, "new_range")
        if rect.rows == 1 and rect.cols == 1 and ":" not in new_range:
            raise ExcelToolError("new_range: give the full range, e.g. 'B2:G15'.")
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        old = model.table_rect(table)
        for other in model.meta.get("tables") or []:
            if other is not table and rect.overlaps(model.table_rect(other)):
                raise ExcelToolError(
                    f"new_range: {rect.a1()} overlaps table '{other.get('name')}' ({other.get('range')})."
                )
        if rect.end_col > old.end_col:
            names = {value_to_text(model.value(rect.start_row, c)) for c in _cols(old)
                     if not model.is_empty(rect.start_row, c)}
            for col in _span(old.end_col + 1, rect.end_col):
                if not model.is_empty(rect.start_row, col):
                    continue
                last: str = value_to_text(model.value(rect.start_row, col - 1))
                numbered = re.match(r"^(.+?)(\d+)$", last)
                if numbered:
                    nxt: int = int(numbered.group(2)) + (col - old.end_col)
                    while f"{numbered.group(1)}{nxt}" in names:
                        nxt += 1
                    candidate: str = f"{numbered.group(1)}{nxt}"
                elif last:
                    suffix: int = 2
                    while f"{last}{suffix}" in names:
                        suffix += 1
                    candidate = f"{last}{suffix}"
                else:
                    candidate = f"Column{col - rect.start_col + 1}"
                names.add(candidate)
                header = model.touch(rect.start_row, col)
                header.v, header.display = candidate, None
        for key in [k for k in sorted(model.cells) if old.contains(*k) and not rect.contains(*k)]:
            cell = model.cells[key]
            custom = cell.fmt.get("custom_fill_color")
            for fmt_key in ("fill_color", "font_color", "font_bold",
                            "border_top", "border_right", "border_bottom", "border_left"):
                cell.fmt.pop(fmt_key, None)
            if custom:
                cell.fmt["fill_color"] = custom
            if key[0] == old.start_row and isinstance(cell.v, str) and re.fullmatch(r"Column\d+", cell.v):
                cell.v, cell.display = None, None
            model.dirty.add(key)
        table["range"] = rect.a1_range()
        if not model.meta.get("isFilterEnabled"):
            model.meta["isFilterEnabled"] = True
        apply_table_style(
            model, find_table_style_by_id(table.get("styleId")), rect,
            table.get("tableStyleOptions"), hidden_rows=hidden_filter_rows(model),
        )
        await model.flush_cells()
        await model.save_metadata()
        return {"sheet_id": sheet_id, "previous_range": old.a1_range(), **table_info(model, table)}

    @mcp.tool(annotations=destructive("Convert Table to Range"))
    async def convert_table_to_range(sheet_id: str, table_name: str) -> dict[str, Any]:
        """Remove a table's structure but keep its data and cell formatting (Table Design > Convert To Range).

        The table definition, its filter buttons and any slicers connected to it are
        removed; cell values, colours and borders stay as they are.
        """
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        name: str = str(table.get("name"))
        kept_range: Any = table.get("range")
        model.meta["tables"] = [t for t in model.meta.get("tables") or [] if t is not table]
        set_filter(model, None, False)
        removed = remove_table_slicers(model, name)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "converted": name, "range": kept_range, "slicers_removed": removed}

    @mcp.tool(annotations=destructive("Delete Table"))
    async def delete_table(sheet_id: str, table_name: str) -> dict[str, Any]:
        """Delete a table entirely (selecting the whole table and pressing Delete).

        Removes the table definition, its filter buttons and connected slicers, and wipes
        every cell in the table's range - values as well as the table formatting. To keep
        the data, use convert_table_to_range instead.
        """
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table = model.find_table(table_name)
        rect = model.table_rect(table)
        name: str = str(table.get("name"))
        wiped: int = 0
        for key in [k for k in sorted(model.cells) if rect.contains(*k)]:
            model.cells.pop(key)
            model.dirty.add(key)
            wiped += 1
        model.meta["tables"] = [t for t in model.meta.get("tables") or [] if t is not table]
        set_filter(model, None, False)
        removed = remove_table_slicers(model, name)
        await model.flush_cells()
        await model.save_metadata()
        return {"sheet_id": sheet_id, "deleted": name, "range": rect.a1_range(),
                "cells_cleared": wiped, "slicers_removed": removed}

    @mcp.tool(annotations=destructive("Remove Duplicates"))
    async def remove_duplicates(
        sheet_id: str,
        table_name: str | None = None,
        range: str | None = None,
        columns: list[str] | None = None,
        has_headers: bool = True,
    ) -> dict[str, Any]:
        """Remove duplicate rows from a table or range (Table Design / Data > Remove Duplicates).

        Pass `table_name` for a table, or `range` (A1) for a plain range. Rows are compared
        on `columns` - header names (or column letters such as 'C') - and all columns when
        omitted; the first occurrence of each combination is kept and the remaining rows
        move up. With `has_headers` (default) the first row is not compared. A table's
        range shrinks to the remaining rows and its style is re-applied. Returns how many
        duplicates were removed and how many unique rows remain.
        """
        if bool(table_name) == bool(range):
            raise ExcelToolError("Pass exactly one of table_name or range.")
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        table: dict[str, Any] | None = model.find_table(table_name) if table_name else None
        rect: Rect = model.table_rect(table) if table else parse_range(range or "")
        data_start: int = rect.start_row + 1 if has_headers else rect.start_row
        selected: list[int] = list(_cols(rect))
        if columns:
            headers = {value_to_text(model.value(rect.start_row, c)).strip().lower(): c for c in _cols(rect)}
            selected = []
            for entry in columns:
                key: str = str(entry).strip()
                if has_headers and key.lower() in headers:
                    selected.append(headers[key.lower()])
                    continue
                letter = re.fullmatch(r"\$?([A-Za-z]{1,3})", key)
                if letter:
                    from excel_mcp.a1 import col_index

                    col = col_index(letter.group(1))
                    if rect.start_col <= col <= rect.end_col:
                        selected.append(col)
                        continue
                raise ExcelToolError(
                    f"columns: '{entry}' is not a header of this range "
                    f"(headers: {', '.join(k for k in headers) or 'none'}) nor a column letter inside it."
                )
        chosen: set[int] = set(selected)
        rows: list[tuple[tuple[str, ...], list[Any]]] = []
        for row in _span(data_start, rect.end_row):
            cells = [model.get(row, c) for c in _cols(rect)]
            key_values = tuple(
                (cell.display_text() if cell else "") for cell, c in zip(cells, _cols(rect)) if c in chosen
            )
            rows.append((key_values, cells))
        seen: set[tuple[str, ...]] = set()
        kept: list[list[Any]] = []
        for key_values, cells in rows:
            if key_values in seen:
                continue
            seen.add(key_values)
            kept.append(cells)
        removed: int = len(rows) - len(kept)
        if removed:
            import copy

            snapshots = [[copy.deepcopy(c) for c in cells] for cells in kept]
            for offset, row in enumerate(_span(data_start, rect.end_row)):
                for c_off, col in enumerate(_cols(rect)):
                    source = snapshots[offset][c_off] if offset < len(snapshots) else None
                    if source is None or not source.has_anything():
                        if (row, col) in model.cells:
                            model.cells.pop((row, col))
                            model.dirty.add((row, col))
                        continue
                    target = model.touch(row, col)
                    target.v, target.f, target.display = source.v, source.f, source.display
                    target.fmt, target.dv, target.hl = source.fmt, source.dv, source.hl
            if table is not None:
                header_offset: int = 1 if has_headers else 0
                new_end: int = min(rect.end_row, rect.start_row + header_offset + len(kept) - 1)
                shrunk = Rect(rect.start_row, max(new_end, rect.start_row), rect.start_col, rect.end_col)
                table["range"] = shrunk.a1_range()
                apply_table_style(
                    model, find_table_style_by_id(table.get("styleId")), shrunk,
                    table.get("tableStyleOptions"), hidden_rows=hidden_filter_rows(model),
                )
            await model.flush_cells()
            if table is not None:
                await model.save_metadata()
        out: dict[str, Any] = {
            "sheet_id": sheet_id, "duplicates_removed": removed, "unique_remaining": len(kept),
            "message": ("No duplicate values found." if removed == 0 else
                        f"{removed} duplicate values found and removed; {len(kept)} unique values remain."),
        }
        if table is not None:
            out["table"] = table_info(model, table)
        return out


def _cols(rect: Rect) -> range:
    """Column indexes of a rect (tools take a ``range`` argument, hiding the builtin)."""
    return range(rect.start_col, rect.end_col + 1)


def _span(start: int, end: int) -> range:
    return range(start, end + 1)


def _rect_has_data(model: SheetModel, rect: Rect) -> bool:
    return any(not model.is_empty(r, c) for r in _span(rect.start_row, rect.end_row) for c in _cols(rect))


def _toggle_option(
    model: SheetModel, table: dict[str, Any], style: dict[str, str], key: str, value: bool,
) -> bool:
    """One checkbox click of the Table Style Options group (``handleTableStyleOptionsChange``)."""
    previous: dict[str, Any] = _options(table)
    if bool(previous.get(key)) == value:
        return False
    if key == "filterButton" and value and not previous.get("headerRow"):
        raise ExcelToolError("filter_button: the filter button needs the header row; turn header_row on first.")
    options: dict[str, Any] = {**previous, key: value}
    if key == "headerRow":
        options["filterButton"] = value
    rect = model.table_rect(table)
    if key == "headerRow":
        if value:
            if rect.start_row - 1 < 0:
                raise ExcelToolError("header_row: there is no row above the table to hold the header row.")
            grown = Rect(rect.start_row - 1, rect.end_row, rect.start_col, rect.end_col)
            overrides = {(grown.start_row, c): f"Column{i + 1}" for i, c in enumerate(_cols(grown))}
            table["range"], table["tableStyleOptions"] = grown.a1_range(), options
            if options.get("filterButton"):
                set_filter(model, grown, True)
            apply_table_style(model, style, grown, options, overrides)
        else:
            for col in _cols(rect):
                clear_table_cell(model, rect.start_row, col)
            shrunk = Rect(rect.start_row + 1, rect.end_row, rect.start_col, rect.end_col)
            table["range"], table["tableStyleOptions"] = shrunk.a1_range(), options
            set_filter(model, None, False)
            apply_table_style(model, style, shrunk, options)
        return True
    if key == "totalRow":
        total_row: int = rect.end_row + 1
        if value:
            data_start: int = rect.start_row + 1 if options.get("headerRow") else rect.start_row
            total: float = 0.0
            for row in _span(data_start, rect.end_row):
                cell_value = model.value(row, rect.end_col)
                if isinstance(cell_value, bool):
                    continue
                if isinstance(cell_value, (int, float)):
                    total += float(cell_value)
                elif isinstance(cell_value, str) and cell_value != "":
                    match = re.match(r"^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", cell_value)
                    if match:
                        total += float(match.group(0))
            overrides = {(total_row, rect.start_col): "Total", (total_row, rect.end_col): total}
            table["tableStyleOptions"] = options
            apply_table_style(model, style, rect, options, overrides)
        else:
            for col in _cols(rect):
                clear_table_cell(model, total_row, col)
            table["tableStyleOptions"] = options
            apply_table_style(model, style, rect, options)
        return True
    table["tableStyleOptions"] = options
    if options.get("headerRow") and options.get("filterButton"):
        set_filter(model, rect, True)
    elif not options.get("filterButton"):
        set_filter(model, None, False)
    apply_table_style(model, style, rect, options)
    return True
