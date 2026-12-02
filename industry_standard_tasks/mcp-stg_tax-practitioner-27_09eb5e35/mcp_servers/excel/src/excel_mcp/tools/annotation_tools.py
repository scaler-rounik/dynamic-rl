"""Cell notes, conditional-formatting rules and named ranges."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import evidence
from excel_mcp.a1 import cell_a1, parse_cell
from excel_mcp.client import backend, workbook_ref
from excel_mcp.errors import ExcelToolError
from excel_mcp.identity import current_user, user_directory
from excel_mcp.model import fetch_sheet, fetch_workbook_full
from excel_mcp.tools._common import destructive, read_only, require_text


async def _target_sheets(workbook_id: str | None, sheet_id: str | None) -> list[dict[str, Any]]:
    """The sheets a workbook-or-sheet read tool covers, in tab order."""
    if bool(sheet_id) == bool(workbook_id):
        raise ExcelToolError("Pass exactly one of sheet_id or workbook_id.")
    if sheet_id:
        return [await fetch_sheet(sheet_id)]
    return (await fetch_workbook_full(workbook_id or ""))["sheets"]


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Notes"))
    async def list_notes(workbook_id: str | None = None, sheet_id: str | None = None) -> dict[str, Any]:
        """List the cell notes of one sheet or of every sheet in a workbook (Review > Notes).

        A note is the small annotation attached to a cell (the corner marker), separate
        from comment threads (see list_comments). Pass `sheet_id` or `workbook_id`. Each
        note has its id, sheet, cell, full text, author (id, name, email) and when it was
        written and last changed. The grid - and read_cells - only marks the cells that
        carry a note (`has_note`); the text shows when a marker is hovered or after
        Review > Notes > Show All Notes, and this tool is that step.
        """
        sheets = await _target_sheets(workbook_id, sheet_id)
        users = await user_directory()
        notes: list[dict[str, Any]] = []
        for sheet in sheets:
            notes.extend(evidence.note_view(row, users, sheet["name"]) for row in await evidence.fetch_notes(sheet["id"]))
        return {"total": len(notes), "notes": notes}

    @mcp.tool(annotations=destructive("Set Note"))
    async def set_note(sheet_id: str, cell: str, content: str) -> dict[str, Any]:
        """Add a note to a cell, or replace the text of the note already there (Review > New Note / Edit Note).

        `content` is the note's text and must not be empty (use delete_note to remove a
        note). A cell holds at most one note. A new note is written as the current user;
        editing keeps the note's original author, as in the app.
        """
        text: str = require_text(content, "content")
        row, col = parse_cell(cell)
        sheet = await fetch_sheet(sheet_id)
        existing = await backend.get("/notes/cell", sheet_id=sheet_id, row=row, col=col)
        if existing:
            saved = await backend.patch(f"/notes/{existing['id']}", json={"content": text})
        else:
            author = await current_user()
            saved = await backend.post("/notes", json={
                "workbook_id": sheet["workbook_id"], "sheet_id": sheet_id, "user_id": author["id"],
                "row": row, "col": col, "content": text, "cell_ref": cell_a1(row, col),
            })
        return {
            **evidence.note_view(saved, await user_directory(), sheet["name"]),
            "replaced_existing_note": bool(existing),
        }

    @mcp.tool(annotations=destructive("Delete Note"))
    async def delete_note(sheet_id: str, cell: str) -> dict[str, Any]:
        """Remove the note attached to a cell (Review > Delete Note). The cell's value is untouched.

        Fails when the cell has no note; use list_notes to see which cells have one.
        """
        row, col = parse_cell(cell)
        sheet = await fetch_sheet(sheet_id)
        existing = await backend.get("/notes/cell", sheet_id=sheet_id, row=row, col=col)
        if not existing:
            raise ExcelToolError(f"cell: {cell_a1(row, col)} on sheet '{sheet['name']}' has no note.")
        await backend.delete(f"/notes/{existing['id']}")
        return {"deleted": True, "sheet_id": sheet_id, "cell": cell_a1(row, col), "note_id": existing["id"]}

    @mcp.tool(annotations=read_only("List Conditional Formatting Rules"))
    async def list_conditional_formatting_rules(
        workbook_id: str | None = None, sheet_id: str | None = None,
    ) -> dict[str, Any]:
        """List conditional-formatting rules as configured (Home > Conditional Formatting > Manage Rules).

        Pass `sheet_id` or `workbook_id`. Rules are returned per sheet in evaluation order
        (priority 1 first). Each rule has the range it applies to, its condition both as the
        Manage Rules pane words it (`rule`, e.g. 'Cell Value < 0') and as stored
        (`rule_type`, `operator`, `values`), the format it applies (`fill_color`,
        `font_color`, `bold`...), `stop_if_true` and `enabled`.

        This is the only place the rules are: the grid shows just the colour a rule
        currently paints (read_cells with include_formatting=true reports it as `shown`),
        never the rule, and nothing shows a rule that is switched off or matches no cell.
        get_workbook, get_sheet and read_cells do not say whether a sheet has rules.
        """
        sheets = await _target_sheets(workbook_id, sheet_id)
        rules: list[dict[str, Any]] = []
        for sheet in sheets:
            rules.extend(evidence.rule_view(rule, sheet["name"]) for rule in await evidence.fetch_rules(sheet["id"]))
        return {"total": len(rules), "rules": rules}

    @mcp.tool(annotations=read_only("List Named Ranges"))
    async def list_named_ranges(workbook_id: str) -> dict[str, Any]:
        """List a workbook's named ranges (Formulas > Name Manager): name and the range it refers to."""
        await fetch_workbook_full(workbook_id)
        rows: list[dict[str, Any]] = []
        skip: int = 0
        while True:
            page = await backend.get(f"/named-ranges/workbook/{workbook_ref(workbook_id)}", skip=skip, limit=1000)
            batch: list[dict[str, Any]] = (page or {}).get("named_ranges") or []
            rows.extend(batch)
            skip += len(batch)
            if len(batch) < 1000:
                break
        names = [
            {"id": r["id"], "name": r.get("name"), "refers_to": r.get("range_ref"), "sheet_id": r.get("sheet_id")}
            for r in sorted(rows, key=lambda r: str(r.get("name") or "").lower())
        ]
        return {"workbook_id": workbook_id, "total": len(names), "named_ranges": names}
