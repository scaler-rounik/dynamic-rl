"""PivotTables. A PivotTable is a definition stored in the sheet's metadata JSON."""

from __future__ import annotations

import random
import re
import time
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from excel_mcp.a1 import Rect, parse_cell, parse_range, strip_ref, try_parse_range
from excel_mcp.client import backend
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel, fetch_workbook_full, parse_metadata, serialize_metadata
from excel_mcp import pivotcalc
from excel_mcp.tablestyle import load_styles, resolve_style
from excel_mcp.tools._common import additive, destructive, read_only, require_text

Aggregation = Literal[
    "SUM", "COUNT", "COUNTA", "COUNTUNIQUE", "AVERAGE", "MAX", "MIN", "MEDIAN",
    "PRODUCT", "STDEV", "STDEVP", "VAR", "VARP",
]
_BASE36: str = "0123456789abcdefghijklmnopqrstuvwxyz"


class PivotValue(BaseModel):
    """A field placed in the Values zone."""

    field: str = Field(description="Source column header to summarise")
    aggregation: Aggregation | None = Field(
        default=None, description="How to summarise it; default SUM for numeric columns, COUNT otherwise",
    )


def _instance_id() -> str:
    return f"{int(time.time() * 1000)}_{''.join(random.choice(_BASE36) for _ in range(9))}"


def _is_date_format(nf: Any) -> bool:
    if not nf:
        return False
    text: str = str(nf).lower()
    if text == "general":
        return False
    if "date" in text:
        return True
    has_year = re.search(r"y{2,4}", text) is not None
    return has_year or (re.search(r"m{1,4}", text) is not None and re.search(r"d{1,4}", text) is not None)


def source_fields(source: SheetModel, source_range: str) -> list[dict[str, Any]]:
    """Port of ``extractFieldsFromRange``: one field per column of the source range."""
    rect = try_parse_range(source_range)
    if rect is None:
        return []
    header_row: int = rect.start_row
    for row in range(rect.start_row, rect.end_row + 1):
        if any(source.value(row, c) is not None for c in range(rect.start_col, rect.end_col + 1)):
            header_row = row
            break
    fields: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for col in range(rect.start_col, rect.end_col + 1):
        header = source.get(header_row, col)
        name: str = header.display_text().strip() if header and header.v is not None else f"Field{col - rect.start_col + 1}"
        count: int = seen.get(name, 0)
        seen[name] = count + 1
        if count > 0:
            name = f"{name}{count + 1}"
        unique: set[str] = set()
        numeric = non_empty = 0
        for row in range(header_row + 1, rect.end_row + 1):
            cell = source.get(row, col)
            if cell is None or cell.v is None or cell.v == "":
                continue
            unique.add(cell.display_text())
            if row <= header_row + min(rect.end_row - header_row, 100):
                non_empty += 1
                is_number = isinstance(cell.calc_value(), (int, float)) and not isinstance(cell.v, bool)
                if is_number and not _is_date_format(cell.fmt.get("number_format")):
                    numeric += 1
        fields.append({
            "index": col - rect.start_col, "name": name,
            "isNumeric": non_empty > 0 and numeric / non_empty > 0.5,
            "uniqueValues": sorted(unique),
        })
    return fields


async def _source_model(model: SheetModel, pivot: dict[str, Any]) -> SheetModel:
    source_id: Any = pivot.get("sourceSheetId")
    if source_id and source_id != model.id:
        return await SheetModel.load(str(source_id))
    return model


def _pick(fields: list[dict[str, Any]], name: str, arg: str) -> dict[str, Any]:
    wanted: str = name.strip().lower()
    for fld in fields:
        if fld["name"].lower() == wanted:
            return fld
    raise ExcelToolError(
        f"{arg}: '{name}' is not a column of the PivotTable's source data "
        f"(available fields: {', '.join(f['name'] for f in fields) or 'none'})."
    )


def _clear_rendered(model: SheetModel, pivot: dict[str, Any]) -> None:
    """Best-effort removal of the cells the UI last rendered for this PivotTable."""
    dims: Any = pivot.get("lastRenderedDimensions")
    loc = try_parse_range(str(pivot.get("location") or ""))
    if not isinstance(dims, dict) or loc is None:
        return
    rows, cols = int(dims.get("rows") or 0), int(dims.get("cols") or 0)
    for key in [k for k in list(model.cells) if loc.start_row <= k[0] < loc.start_row + rows
                and loc.start_col <= k[1] < loc.start_col + cols]:
        model.cells.pop(key)
        model.dirty.add(key)


async def _new_sheet_for_pivot(workbook_id: str, pivot: dict[str, Any]) -> dict[str, Any]:
    """Create ``Sheet<N>`` and store the PivotTable on it (the UI's ``addSheetWithPivotTable``)."""
    workbook = await fetch_workbook_full(workbook_id)
    names = {s["name"] for s in workbook["sheets"]}
    counter: int = len(workbook["sheets"]) + 1
    while f"Sheet{counter}" in names:
        counter += 1
    created = await backend.post("/sheets", json={
        "workbook_id": workbook_id, "name": f"Sheet{counter}", "sheet_index": len(workbook["sheets"]),
    })
    meta = parse_metadata(created.get("metadata_json"))
    meta["pivotTables"] = [pivot]
    return await backend.patch(f"/sheets/{created['id']}", json={"metadata_json": serialize_metadata(meta)})


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Read Pivot Table"))
    async def read_pivot_table(sheet_id: str, pivot_table_name: str | None = None) -> dict[str, Any]:
        """Read what a PivotTable shows: its row and column groups, the summarised values and the totals.

        The app draws a PivotTable in the browser from its definition, so its figures are
        not cells and read_cells does not return them. This tool works them out the same
        way: the source rows that pass the PivotTable's filters and slicers, grouped by the
        Rows and Columns fields, each Values field summarised (SUM, COUNT, AVERAGE...), in
        the PivotTable's sort order. Use it to check a PivotTable you built.

        `sheet_id` is the sheet the PivotTable is on (list_sheet_objects shows the names);
        `pivot_table_name` may be left out when the sheet has only one. Returns the fields
        in each zone, `header` and `table` (one line per row group, then 'Grand Total';
        null where a group has no source rows), and how many source rows were included.
        It is the figures, not the drawn layout: no indents, subtotal lines or number
        formats.
        """
        model = await SheetModel.load(sheet_id)
        pivots: list[dict[str, Any]] = model.meta.get("pivotTables") or []
        if pivot_table_name:
            pivot = model.find_pivot(pivot_table_name)
        elif len(pivots) == 1:
            pivot = pivots[0]
        elif not pivots:
            raise ExcelToolError(
                f"Sheet '{model.name}' has no PivotTable. list_sheet_objects shows what a sheet holds; "
                "get_workbook lists the PivotTables of every sheet."
            )
        else:
            raise ExcelToolError(
                f"pivot_table_name: sheet '{model.name}' has {len(pivots)} PivotTables "
                f"({', '.join(str(p.get('name')) for p in pivots)}); say which one."
            )
        source = await _source_model(model, pivot)
        rect = try_parse_range(strip_ref(str(pivot.get("sourceRange") or "")))
        if rect is None:
            raise ExcelToolError(
                f"PivotTable '{pivot.get('name')}' has an unreadable source range '{pivot.get('sourceRange')}'."
            )
        config: dict[str, Any] = pivot.get("config") or {}
        slicers = [
            (int(s.get("columnIndex") or 0), [str(v) for v in s.get("selectedValues") or []])
            for s in model.meta.get("slicers") or []
            if s.get("pivotTableName") == pivot.get("name") and s.get("selectedValues")
        ]
        worked = pivotcalc.calculate(source.get, rect, config, slicers)
        values: list[dict[str, Any]] = list(config.get("values") or [])
        out: dict[str, Any] = {
            "sheet_id": sheet_id, "sheet_name": model.name, "pivot_table_name": pivot.get("name"),
            "location": pivot.get("location"),
            "source_sheet_id": source.id, "source_sheet_name": source.name, "source_range": rect.a1(),
            "rows": [f.get("name") for f in config.get("rows") or []],
            "columns": [f.get("name") for f in config.get("columns") or []],
            "values": [
                {"field": f.get("name"), "aggregation": f.get("sumtype") or "SUM",
                 "label": pivotcalc.value_label(values, position)}
                for position, f in enumerate(values)
            ],
            "filters": [
                {"field": f.get("name"), "zone": zone, "selected_values": f.get("selectedValues")}
                for zone in ("filters", "rows") for f in config.get(zone) or [] if f.get("selectedValues")
            ],
            **worked,
        }
        if not (out["rows"] or out["columns"] or out["values"]):
            out["note"] = "This PivotTable has no fields yet, so it shows nothing; add them with update_pivot_table_fields."
        elif any(f.get("showValueAs") not in (None, "", "none", "normal") for f in values):
            out["note"] = ("A value field is set to show its values as a percentage or difference; `table` "
                           "holds the plain summarised figures.")
        return out

    @mcp.tool(annotations=additive("Create Pivot Table"))
    async def create_pivot_table(
        source_sheet_id: str,
        source_range: str,
        destination: Literal["new_sheet", "existing_sheet"] = "new_sheet",
        location: str | None = None,
    ) -> dict[str, Any]:
        """Create an empty PivotTable from a data range (Insert > PivotTable).

        - `source_range`: A1 range of the data including its header row, e.g. 'A1:D20'.
          As in the app, a single cell - or a range that does not cover all the data on the
          sheet - is expanded to the sheet's whole used range, and a small selection inside
          a table expands to that table.
        - `destination`: 'new_sheet' creates a new sheet named "Sheet<N>" and places the
          PivotTable at A3; 'existing_sheet' places it on the source sheet at `location`
          (a cell such as 'H3'; default A3).
        The PivotTable is named "PivotTable<N>" and starts with no fields - add them with
        update_pivot_table_fields. Returns its name, the sheet it is on and the available
        source fields.
        """
        source = await SheetModel.load(source_sheet_id)
        source.ensure_editable()
        cleaned: str = strip_ref(source_range)
        rect: Rect = parse_range(cleaned, "source_range")
        used = source.used_range()
        single: bool = rect.rows == 1 and rect.cols == 1
        huge: bool = (rect.rows - 1 > 100 or rect.cols - 1 > 50) or (rect.start_row == 0 and rect.start_col == 0 and rect.end_row >= 999)
        beyond: bool = used is not None and (
            used.end_col > rect.end_col or used.end_row > rect.end_row
            or used.start_col < rect.start_col or used.start_row < rect.start_row
        )
        if single or huge or beyond:
            if used is not None and (used.rows > 1 or used.cols > 1):
                rect = used
            else:
                grown = source.expand_region(rect.start_row, rect.start_col)
                if grown.rows > 1 or grown.cols > 1:
                    rect = grown
        normalized: str = rect.a1()
        if rect.rows <= 2 and rect.cols <= 2:
            for table in source.meta.get("tables") or []:
                t_rect = source.table_rect(table)
                if (t_rect.start_row <= rect.start_row and rect.end_row <= t_rect.end_row
                        and t_rect.start_col <= rect.start_col and rect.end_col <= t_rect.end_col):
                    normalized = str(table["range"])
                    break
        place: str = "A3"
        if destination == "existing_sheet" and location:
            row, col = parse_cell(location, "location")
            from excel_mcp.a1 import cell_a1

            place = cell_a1(row, col)
        workbook = await source.workbook()
        highest: int = 0
        for sheet in workbook["sheets"]:
            for existing in parse_metadata(sheet.get("metadata_json")).get("pivotTables") or []:
                match = re.fullmatch(r"PivotTable(\d+)", str(existing.get("name", "")))
                if match:
                    highest = max(highest, int(match.group(1)))
        pivot: dict[str, Any] = {
            "name": f"PivotTable{highest + 1}", "sourceRange": normalized, "location": place,
            "sourceSheetId": source.id,
            "config": {"filters": [], "rows": [], "columns": [], "values": []},
            "style": dict(load_styles("pivot")["medium"][1]),
        }
        if destination == "new_sheet":
            target = await _new_sheet_for_pivot(source.workbook_id, pivot)
            sheet_id, sheet_name = target["id"], target["name"]
        else:
            source.meta["pivotTables"] = [
                p for p in source.meta.get("pivotTables") or [] if p.get("name") != pivot["name"]
            ] + [pivot]
            await source.save_metadata()
            sheet_id, sheet_name = source.id, source.name
        fields = source_fields(source, normalized)
        return {
            "pivot_table_name": pivot["name"], "sheet_id": sheet_id, "sheet_name": sheet_name,
            "location": place, "source_sheet_id": source.id, "source_range": normalized,
            "available_fields": [{"name": f["name"], "numeric": f["isNumeric"]} for f in fields],
        }

    @mcp.tool(annotations=destructive("Update Pivot Table Fields"))
    async def update_pivot_table_fields(
        sheet_id: str,
        pivot_table_name: str,
        rows: list[str] | None = None,
        columns: list[str] | None = None,
        values: list[PivotValue] | None = None,
        filters: list[str] | None = None,
    ) -> dict[str, Any]:
        """Set which fields are in a PivotTable's Rows, Columns, Values and Filters zones.

        This is the PivotTable Fields panel. Each argument replaces that zone's field list
        in the order given; omit an argument to leave the zone as it is, pass [] to empty
        it. Fields are source column headers (case-insensitive). `values` entries are
        {field, aggregation}; aggregation defaults to SUM for numeric columns and COUNT
        otherwise (SUM, COUNT, COUNTA, COUNTUNIQUE, AVERAGE, MAX, MIN, MEDIAN, PRODUCT,
        STDEV, STDEVP, VAR, VARP). A field may be in only one of Rows / Columns / Filters.
        `sheet_id` is the sheet the PivotTable is on (see list_sheet_objects).
        """
        if rows is None and columns is None and values is None and filters is None:
            raise ExcelToolError("Pass at least one of rows, columns, values or filters.")
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        source = await _source_model(model, pivot)
        fields = source_fields(source, str(pivot.get("sourceRange") or ""))
        config: dict[str, Any] = dict(pivot.get("config") or {})
        for zone in ("filters", "rows", "columns", "values"):
            config[zone] = list(config.get(zone) or [])
        requested = {"rows": rows, "columns": columns, "filters": filters}
        for zone, names in requested.items():
            if names is None:
                continue
            built: list[dict[str, Any]] = []
            for name in names:
                src = _pick(fields, name, zone)
                if any(f["index"] == src["index"] for f in built):
                    raise ExcelToolError(f"{zone}: field '{src['name']}' is listed twice.")
                kept = next((f for f in config[zone] if f.get("index") == src["index"]), None)
                if kept is not None:
                    built.append(kept)
                    continue
                entry: dict[str, Any] = {"index": src["index"], "name": src["name"], "isNumeric": src["isNumeric"]}
                if zone == "filters":
                    entry["uniqueValues"] = src["uniqueValues"]
                built.append(entry)
            config[zone] = built
        placed: dict[int, str] = {}
        for zone in ("rows", "columns", "filters"):
            for fld in config[zone]:
                if fld.get("index") in placed:
                    raise ExcelToolError(
                        f"Field '{fld.get('name')}' cannot be in both {placed[fld['index']]} and {zone}; "
                        "a field may be in only one of Rows, Columns and Filters."
                    )
                placed[fld["index"]] = zone
        if values is not None:
            built_values: list[dict[str, Any]] = []
            pool: list[dict[str, Any]] = list(config["values"])
            for item in values:
                src = _pick(fields, item.field, "values")
                kind: str = item.aggregation or ("SUM" if src["isNumeric"] else "COUNT")
                kept = next((f for f in pool if f.get("index") == src["index"]
                             and (f.get("sumtype") or "SUM") == kind), None)
                if kept is not None:
                    pool.remove(kept)
                    built_values.append(kept)
                    continue
                built_values.append({
                    "index": src["index"], "name": src["name"], "isNumeric": src["isNumeric"],
                    "sumtype": kind, "instanceId": _instance_id(),
                })
            config["values"] = built_values
        pivot["config"] = {zone: config[zone] for zone in ("filters", "rows", "columns", "values")}
        await model.save_metadata()
        return {"sheet_id": sheet_id, "pivot_table_name": pivot["name"], "config": pivot["config"]}

    @mcp.tool(annotations=destructive("Delete Pivot Table"))
    async def delete_pivot_table(sheet_id: str, pivot_table_name: str) -> dict[str, Any]:
        """Delete a PivotTable from its sheet (PivotTable Analyze > Actions > Delete PivotTable).

        Also removes slicers and timelines connected to it, as the app does.
        """
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        name: str = str(pivot.get("name"))
        _clear_rendered(model, pivot)
        model.meta["pivotTables"] = [p for p in model.meta.get("pivotTables") or [] if p is not pivot]
        slicers = [s["id"] for s in model.meta.get("slicers") or [] if s.get("pivotTableName") == name]
        model.meta["slicers"] = [s for s in model.meta.get("slicers") or [] if s.get("pivotTableName") != name]
        model.meta["timelines"] = [t for t in model.meta.get("timelines") or [] if t.get("pivotTableName") != name]
        await model.flush_cells()
        await model.save_metadata()
        return {"sheet_id": sheet_id, "deleted": name, "slicers_removed": slicers}

    @mcp.tool(annotations=destructive("Rename Pivot Table"))
    async def rename_pivot_table(sheet_id: str, pivot_table_name: str, new_name: str) -> dict[str, Any]:
        """Rename a PivotTable (the name box on the PivotTable Analyze tab).

        `new_name` must not be empty or already used by another PivotTable on the sheet.
        As in the app, only the PivotTable itself is renamed: slicers that were inserted for
        it keep the old name as their link (the result lists them); re-insert a slicer with
        insert_slicer if it should follow the renamed PivotTable.
        """
        name: str = require_text(new_name, "new_name", 255)
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        if any(p is not pivot and str(p.get("name", "")).lower() == name.lower()
               for p in model.meta.get("pivotTables") or []):
            raise ExcelToolError(f"new_name: another PivotTable on this sheet is already named '{name}'.")
        previous: str = str(pivot.get("name"))
        pivot["name"] = name
        await model.save_metadata()
        result: dict[str, Any] = {"sheet_id": sheet_id, "previous_name": previous, "pivot_table_name": name}
        linked = [s.get("id") for s in model.meta.get("slicers") or []
                  if previous.lower() != name.lower() and str(s.get("pivotTableName") or "").lower() == previous.lower()]
        if linked:
            result["slicers_still_linked_to_previous_name"] = linked
        return result

    @mcp.tool(annotations=destructive("Move Pivot Table"))
    async def move_pivot_table(
        sheet_id: str,
        pivot_table_name: str,
        destination: Literal["existing_sheet", "new_sheet"] = "existing_sheet",
        location: str | None = None,
    ) -> dict[str, Any]:
        """Move a PivotTable (PivotTable Analyze > Move PivotTable).

        `destination='existing_sheet'` moves it to the cell `location` (e.g. 'E5') on the
        sheet it is on; `destination='new_sheet'` creates a new sheet "Sheet<N>" and moves
        it there at A3. Returns the sheet it now lives on.
        """
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        _clear_rendered(model, pivot)
        moved: dict[str, Any] = {k: v for k, v in pivot.items() if k != "lastRenderedDimensions"}
        remaining = [p for p in model.meta.get("pivotTables") or [] if p is not pivot]
        if destination == "new_sheet":
            moved["location"] = "A3"
            model.meta["pivotTables"] = remaining
            await model.flush_cells()
            await model.save_metadata()
            target = await _new_sheet_for_pivot(model.workbook_id, moved)
            return {"pivot_table_name": moved["name"], "sheet_id": target["id"],
                    "sheet_name": target["name"], "location": "A3", "moved_from_sheet_id": sheet_id}
        if not location:
            raise ExcelToolError("location: required when destination is 'existing_sheet' (e.g. 'E5').")
        row, col = parse_cell(location, "location")
        from excel_mcp.a1 import cell_a1

        moved["location"] = cell_a1(row, col)
        model.meta["pivotTables"] = remaining + [moved]
        await model.flush_cells()
        await model.save_metadata()
        return {"pivot_table_name": moved["name"], "sheet_id": sheet_id, "sheet_name": model.name,
                "location": moved["location"]}

    @mcp.tool(annotations=destructive("Set Pivot Table Style"))
    async def set_pivot_table_style(sheet_id: str, pivot_table_name: str, style: str) -> dict[str, Any]:
        """Apply a visual style to a PivotTable (PivotTable Styles gallery).

        `style` must be one of the app's styles, e.g. 'Turquoise, Pivot Style Light 2' or
        'Dark Teal, Pivot Style Medium 2' ('Light 2' / 'Medium 2' also work). Names that are
        not in the gallery are rejected - see list_styles(kind='pivot').
        """
        chosen = resolve_style("pivot", style)
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        pivot["style"] = dict(chosen)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "pivot_table_name": pivot["name"], "style": chosen["tooltip"]}

    @mcp.tool(annotations=destructive("Filter Pivot Table"))
    async def filter_pivot_table(
        sheet_id: str, pivot_table_name: str, field: str, selected_values: list[str],
    ) -> dict[str, Any]:
        """Choose which values of a field a PivotTable shows (the filter dropdown's checkboxes).

        `field` must already be in the PivotTable's Filters zone (or Rows / Columns) - add it
        with update_pivot_table_fields. `selected_values` are the items to keep; they must be
        values that occur in that source column. Selecting every value, or passing [], clears
        the filter. Slicers on the same field are kept in sync.
        """
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        config: dict[str, Any] = pivot.get("config") or {}
        target: dict[str, Any] | None = None
        for zone in ("filters", "rows", "columns"):
            target = next((f for f in config.get(zone) or []
                           if str(f.get("name", "")).lower() == field.strip().lower()), None)
            if target is not None:
                break
        if target is None:
            raise ExcelToolError(
                f"field: '{field}' is not in the Filters, Rows or Columns zone of '{pivot.get('name')}'. "
                "Add it with update_pivot_table_fields first."
            )
        source = await _source_model(model, pivot)
        src = next((f for f in source_fields(source, str(pivot.get("sourceRange") or ""))
                    if f["index"] == target.get("index")), None)
        unique: list[str] = (src or {}).get("uniqueValues") or target.get("uniqueValues") or []
        lookup = {u.lower(): u for u in unique}
        chosen: list[str] = []
        for value in selected_values:
            key: str = str(value).strip().lower()
            if key not in lookup:
                raise ExcelToolError(
                    f"selected_values: '{value}' does not occur in field '{target.get('name')}' "
                    f"(values: {', '.join(unique[:30]) or 'none'})."
                )
            if lookup[key] not in chosen:
                chosen.append(lookup[key])
        all_selected: bool = len(chosen) == 0 or len(chosen) == len(unique)
        if all_selected:
            target.pop("selectedValues", None)
        else:
            target["selectedValues"] = chosen
        target["uniqueValues"] = unique
        for slicer in model.meta.get("slicers") or []:
            if slicer.get("pivotTableName") == pivot.get("name") and slicer.get("columnIndex") == target.get("index"):
                slicer["selectedValues"] = [] if all_selected else list(chosen)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "pivot_table_name": pivot["name"], "field": target.get("name"),
                "selected_values": None if all_selected else chosen, "filter_cleared": all_selected}

    @mcp.tool(annotations=destructive("Sort Pivot Table"))
    async def sort_pivot_table(
        sheet_id: str,
        pivot_table_name: str,
        order: Literal["asc", "desc"],
        field: str | None = None,
    ) -> dict[str, Any]:
        """Sort a PivotTable's row (or column) labels ascending or descending (label > Sort).

        `field` is a field in the Rows or Columns zone; it defaults to the first Rows field.
        `order` is 'asc' (A to Z / smallest first) or 'desc'.
        """
        model = await SheetModel.load(sheet_id)
        pivot = model.find_pivot(pivot_table_name)
        config: dict[str, Any] = pivot.get("config") or {}
        target: dict[str, Any] | None = None
        zone_name: str = "rows"
        if field is None:
            target = next(iter(config.get("rows") or []), None)
        else:
            for zone_name in ("rows", "columns"):
                target = next((f for f in config.get(zone_name) or []
                               if str(f.get("name", "")).lower() == field.strip().lower()), None)
                if target is not None:
                    break
        if target is None:
            raise ExcelToolError(
                f"field: {'no field is in the Rows zone' if field is None else repr(field) + ' is not in Rows or Columns'}"
                f" of '{pivot.get('name')}'. Add a row field with update_pivot_table_fields first."
            )
        target["sortOrder"] = order
        target.pop("sortByValue", None)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "pivot_table_name": pivot["name"], "zone": zone_name,
                "field": target.get("name"), "sort_order": order}
