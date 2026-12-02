"""Sheet (tab) management and freeze-pane tools."""

from __future__ import annotations

import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp.a1 import parse_cell
from excel_mcp.client import backend, sheet_ref
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import fetch_sheet, fetch_workbook_full, parse_metadata
from excel_mcp.tools._common import additive, destructive, read_only
from excel_mcp.tools.workbook_tools import sheet_contents, sheet_summary

_INVALID_SHEET_CHARS = re.compile(r"[:\\/?*\[\]]")


def validate_sheet_name(name: str, siblings: list[dict[str, Any]], own_id: str | None = None) -> str:
    """The same checks the sheet-tab rename box applies."""
    trimmed: str = (name or "").strip()
    if not trimmed:
        raise ExcelToolError("name: Sheet name cannot be empty.")
    if _INVALID_SHEET_CHARS.search(trimmed):
        raise ExcelToolError(
            "name: Sheet name cannot contain any of the following characters: : \\ / ? * [ or ]."
        )
    if len(trimmed) > 31:
        raise ExcelToolError("name: Sheet name cannot exceed 31 characters.")
    if any(s["id"] != own_id and s["name"].lower() == trimmed.lower() for s in siblings):
        raise ExcelToolError("name: There's already a sheet with that name. Try another.")
    return trimmed


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Sheets"))
    async def list_sheets(workbook_id: str, include_hidden: bool = True) -> dict[str, Any]:
        """List the sheets (tabs) of a workbook in tab order, with their ids.

        Hidden sheets are included unless `include_hidden` is false. Use the returned
        sheet ids with every sheet-level and cell-level tool.
        """
        wb = await fetch_workbook_full(workbook_id)
        sheets = [sheet_summary(s) for s in wb["sheets"] if include_hidden or not s.get("is_hidden")]
        return {"workbook_id": workbook_id, "title": wb.get("title"), "total": len(sheets), "sheets": sheets}

    @mcp.tool(annotations=read_only("Get Sheet"))
    async def get_sheet(sheet_id: str) -> dict[str, Any]:
        """Get one sheet's properties and what it holds, without reading every cell.

        Returns its name, tab index, hidden/protected flags, frozen panes, tab colour, the
        names of its tables and PivotTables and the counts of charts, slicers and shapes
        (list_sheet_objects has their definitions), and under `contents`: used range, cell
        and formula counts, which row numbers and column letters are hidden (the gaps in
        the headers), and the filter with its criteria.

        Cell notes and comments are marked on their cells by read_cells and read with
        list_notes / list_comments; conditional-formatting rules are listed by
        list_conditional_formatting_rules (Manage Rules). None of them is counted here.
        """
        sheet = await fetch_sheet(sheet_id)
        meta = parse_metadata(sheet.get("metadata_json"))
        return {
            **sheet_summary(sheet), "workbook_id": sheet["workbook_id"],
            "tab_color": meta.get("tabColor"), "filter_enabled": bool(meta.get("isFilterEnabled")),
            "contents": await sheet_contents(sheet),
        }

    @mcp.tool(annotations=additive("Create Sheet"))
    async def create_sheet(workbook_id: str, name: str | None = None) -> dict[str, Any]:
        """Add a new sheet at the end of a workbook's tabs (the "+" button / Insert).

        Leave `name` empty for the UI's default: the lowest unused "Sheet<N>". A given name
        must be unique in the workbook (case-insensitive), at most 31 characters, and must
        not contain : \\ / ? * [ or ].
        """
        wb = await fetch_workbook_full(workbook_id)
        sheets: list[dict[str, Any]] = wb["sheets"]
        if name and name.strip():
            sheet_name: str = validate_sheet_name(name, sheets)
        else:
            taken = {s["name"] for s in sheets}
            counter: int = 1
            while f"Sheet{counter}" in taken:
                counter += 1
            sheet_name = f"Sheet{counter}"
        created = await backend.post(
            "/sheets", json={"workbook_id": workbook_id, "name": sheet_name, "sheet_index": len(sheets)},
        )
        return {**sheet_summary(created), "workbook_id": workbook_id}

    @mcp.tool(annotations=destructive("Rename Sheet"))
    async def rename_sheet(sheet_id: str, name: str) -> dict[str, Any]:
        """Rename a sheet (double-clicking its tab).

        Rejected when the name is empty, longer than 31 characters, contains any of
        : \\ / ? * [ ], duplicates another sheet in the workbook (case-insensitive), or
        when the sheet is protected.
        """
        sheet = await fetch_sheet(sheet_id)
        if sheet.get("is_protected"):
            raise ExcelToolError(f"Sheet '{sheet['name']}' is protected and cannot be renamed.")
        wb = await fetch_workbook_full(sheet["workbook_id"])
        new_name: str = validate_sheet_name(name, wb["sheets"], own_id=sheet_id)
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"name": new_name})
        return {**sheet_summary(updated), "previous_name": sheet["name"]}

    @mcp.tool(annotations=destructive("Delete Sheet"))
    async def delete_sheet(sheet_id: str) -> dict[str, Any]:
        """Delete a sheet and its cells (tab context menu > Delete).

        A workbook must keep at least one visible sheet, so deleting the only sheet or the
        last visible one is rejected. Protected sheets cannot be deleted.
        """
        sheet = await fetch_sheet(sheet_id)
        if sheet.get("is_protected"):
            raise ExcelToolError(f"Sheet '{sheet['name']}' is protected and cannot be deleted.")
        wb = await fetch_workbook_full(sheet["workbook_id"])
        others = [s for s in wb["sheets"] if s["id"] != sheet_id]
        if not others:
            raise ExcelToolError("A workbook must contain at least one sheet; this is its only sheet.")
        if not any(not s.get("is_hidden") for s in others):
            raise ExcelToolError(
                "A workbook must contain at least one visible sheet; unhide another sheet first."
            )
        await backend.delete(f"/sheets/{sheet_ref(sheet_id)}")
        return {"deleted": True, "sheet_id": sheet_id, "name": sheet["name"], "remaining_sheets": len(others)}

    @mcp.tool(annotations=additive("Duplicate Sheet"))
    async def duplicate_sheet(sheet_id: str) -> dict[str, Any]:
        """Copy a sheet, with its cells and formatting, inside the same workbook.

        As in the UI, the copy is named "<name> (2)" (then (3)...), and is inserted at the
        original's tab position, pushing the original one place to the right.
        """
        sheet = await fetch_sheet(sheet_id)
        wb = await fetch_workbook_full(sheet["workbook_id"])
        sheets: list[dict[str, Any]] = wb["sheets"]
        base: str = re.sub(r"\s*\(\d+\)$", "", sheet["name"])
        taken = {s["name"] for s in sheets}
        counter: int = 2
        while f"{base} ({counter})" in taken:
            counter += 1
        position: int = next((i for i, s in enumerate(sheets) if s["id"] == sheet_id), sheet["sheet_index"])
        created = await backend.post(
            f"/sheets/{sheet_ref(sheet_id)}/duplicate", new_name=f"{base} ({counter})", target_index=position,
        )
        return {**sheet_summary(created), "workbook_id": sheet["workbook_id"], "copied_from": sheet_id}

    @mcp.tool(annotations=destructive("Hide Sheet"))
    async def hide_sheet(sheet_id: str) -> dict[str, Any]:
        """Hide a sheet so its tab no longer shows (tab context menu > Hide).

        Rejected when it is the only visible sheet: at least one sheet must stay visible.
        """
        sheet = await fetch_sheet(sheet_id)
        wb = await fetch_workbook_full(sheet["workbook_id"])
        visible = [s for s in wb["sheets"] if not s.get("is_hidden")]
        if not sheet.get("is_hidden") and len(visible) <= 1:
            raise ExcelToolError(
                "A workbook must contain at least one visible sheet. To hide this sheet, "
                "first insert or unhide another one."
            )
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"is_hidden": True})
        return sheet_summary(updated)

    @mcp.tool(annotations=destructive("Unhide Sheet"))
    async def unhide_sheet(sheet_id: str) -> dict[str, Any]:
        """Make a hidden sheet visible again (tab context menu > Unhide...).

        Rejected when the sheet is not hidden. Use list_sheets to find hidden sheets.
        """
        sheet = await fetch_sheet(sheet_id)
        if not sheet.get("is_hidden"):
            raise ExcelToolError(f"Sheet '{sheet['name']}' is not hidden.")
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"is_hidden": False})
        return sheet_summary(updated)

    @mcp.tool(annotations=destructive("Move Sheet"))
    async def move_sheet(sheet_id: str, new_index: int) -> dict[str, Any]:
        """Move a sheet to another tab position (dragging the tab / Reorder dialog).

        `new_index` is the 0-based position among the workbook's sheets (0 = first tab);
        the sheets in between shift by one. Must be between 0 and the number of sheets - 1.
        """
        sheet = await fetch_sheet(sheet_id)
        wb = await fetch_workbook_full(sheet["workbook_id"])
        count: int = len(wb["sheets"])
        if new_index < 0 or new_index >= count:
            raise ExcelToolError(f"new_index: must be between 0 and {count - 1} (the workbook has {count} sheets).")
        await backend.post(f"/sheets/{sheet_ref(sheet_id)}/move", json={"new_index": new_index})
        after = await fetch_workbook_full(sheet["workbook_id"])
        return {
            "sheet_id": sheet_id, "name": sheet["name"], "previous_index": sheet["sheet_index"],
            "sheet_index": new_index,
            "order": [{"id": s["id"], "name": s["name"], "sheet_index": s["sheet_index"]} for s in after["sheets"]],
        }

    @mcp.tool(annotations=destructive("Freeze Panes"))
    async def freeze_panes(sheet_id: str, cell: str) -> dict[str, Any]:
        """Freeze every row above and every column left of a cell (View > Freeze Panes).

        Example: `cell="C3"` freezes rows 1-2 and columns A-B. `cell="A1"` freezes nothing.
        Replaces any existing freeze on the sheet.
        """
        row, col = parse_cell(cell)
        await fetch_sheet(sheet_id)
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"frozen_rows": row, "frozen_cols": col})
        return {"sheet_id": sheet_id, "frozen_rows": updated["frozen_rows"], "frozen_cols": updated["frozen_cols"]}

    @mcp.tool(annotations=destructive("Freeze Top Row"))
    async def freeze_top_row(sheet_id: str, first_visible_row: int = 1) -> dict[str, Any]:
        """Freeze the top visible row (View > Freeze Panes > Freeze Top Row).

        The UI freezes every row up to and including the first row visible on screen, so
        with the sheet scrolled to the top (`first_visible_row=1`, the default) only row 1
        is frozen; pass another row number to mimic a scrolled view. Frozen columns are
        cleared, as in the UI.
        """
        if first_visible_row < 1:
            raise ExcelToolError("first_visible_row: must be 1 or greater.")
        await fetch_sheet(sheet_id)
        updated = await backend.patch(
            f"/sheets/{sheet_ref(sheet_id)}", json={"frozen_rows": first_visible_row, "frozen_cols": 0},
        )
        return {"sheet_id": sheet_id, "frozen_rows": updated["frozen_rows"], "frozen_cols": updated["frozen_cols"]}

    @mcp.tool(annotations=destructive("Freeze First Column"))
    async def freeze_first_column(sheet_id: str) -> dict[str, Any]:
        """Freeze column A (View > Freeze Panes > Freeze First Column).

        Exactly column A stays pinned while the sheet scrolls sideways, whatever is on screen,
        and frozen rows are cleared, as the UI does. To pin more columns use freeze_panes.
        """
        await fetch_sheet(sheet_id)
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"frozen_rows": 0, "frozen_cols": 1})
        return {"sheet_id": sheet_id, "frozen_rows": updated["frozen_rows"], "frozen_cols": updated["frozen_cols"]}

    @mcp.tool(annotations=destructive("Unfreeze Panes"))
    async def unfreeze_panes(sheet_id: str) -> dict[str, Any]:
        """Remove all frozen rows and columns from a sheet (View > Unfreeze Panes)."""
        await fetch_sheet(sheet_id)
        updated = await backend.patch(f"/sheets/{sheet_ref(sheet_id)}", json={"frozen_rows": 0, "frozen_cols": 0})
        return {"sheet_id": sheet_id, "frozen_rows": updated["frozen_rows"], "frozen_cols": updated["frozen_cols"]}
