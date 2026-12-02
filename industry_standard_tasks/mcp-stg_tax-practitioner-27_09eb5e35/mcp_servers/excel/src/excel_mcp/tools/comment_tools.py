"""Comment threads on cells."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import evidence
from excel_mcp.a1 import cell_a1, parse_cell
from excel_mcp.client import backend
from excel_mcp.errors import BackendError, ExcelToolError
from excel_mcp.identity import current_user, user_directory
from excel_mcp.model import fetch_sheet, fetch_workbook_full
from excel_mcp.tools._common import additive, destructive, read_only, require_text


async def _toggle(comment_id: int, action: str) -> dict[str, Any]:
    try:
        row = await backend.post(f"/comments/{comment_id}/{action}")
    except BackendError as exc:
        if exc.status == 404:
            raise ExcelToolError(
                f"comment_id: no comment with id {comment_id}. Use list_comments to find comment ids."
            ) from exc
        raise
    return evidence.comment_view(row, await user_directory())


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Comments"))
    async def list_comments(
        workbook_id: str | None = None,
        sheet_id: str | None = None,
        include_resolved: bool = True,
    ) -> dict[str, Any]:
        """List the comments of a workbook or of one sheet, replies and resolved threads included.

        Pass `sheet_id` or `workbook_id` (one is required). `comments` has every comment,
        newest first, with its id, sheet, cell, full text, author (id, name, email), people
        mentioned in it, resolved flag and `parent_comment_id` (null for a thread's first
        comment). `threads` groups the same comments per cell thread in reading order.
        Resolving applies to the thread's first comment; resolved threads are listed too
        unless `include_resolved` is false.

        The grid - and read_cells - only marks the cells that carry a thread
        (`has_comment`); the text is in the comments pane (Review > Show Comments) or shows
        when a marker is hovered, and this tool is that step.
        """
        if not sheet_id and not workbook_id:
            raise ExcelToolError("Pass sheet_id or workbook_id.")
        names: dict[str, str] = {}
        if sheet_id:
            sheet = await fetch_sheet(sheet_id)
            names[sheet_id] = sheet["name"]
        else:
            wb = await fetch_workbook_full(workbook_id or "")
            names = {s["id"]: s["name"] for s in wb["sheets"]}
        raw = await evidence.fetch_comments(workbook_id=workbook_id, sheet_id=sheet_id)
        if not include_resolved:
            resolved_roots = {c["id"] for c in raw if c.get("is_resolved") and c.get("parent_comment_id") is None}
            raw = [c for c in raw if not c.get("is_resolved") and c.get("parent_comment_id") not in resolved_roots]
        users = await user_directory()
        rows = [evidence.comment_view(c, users, names.get(c["sheet_id"])) for c in raw]
        threads: list[dict[str, Any]] = []
        for sid in sorted({c["sheet_id"] for c in raw}, key=lambda s: list(names).index(s) if s in names else 10**6):
            for thread in evidence.thread_summaries([c for c in raw if c["sheet_id"] == sid], users):
                threads.append({"sheet_id": sid, "sheet_name": names.get(sid), **thread})
        return {"total": len(rows), "thread_count": len(threads), "comments": rows, "threads": threads}

    @mcp.tool(annotations=additive("Create Comment"))
    async def create_comment(sheet_id: str, cell: str, content: str) -> dict[str, Any]:
        """Add a comment to a cell (Review > New Comment), posted as the current user.

        As in the UI, if the cell already has a comment thread the text is added to that
        thread as a reply; otherwise a new thread is started. `content` must not be empty.
        The author is always the app's current user and the time is the app's own clock.
        A comment sits on one cell: it is stored with that cell as both the start and the
        end of its range, like the comments already in the workbooks.
        """
        text: str = require_text(content, "content")
        row, col = parse_cell(cell)
        sheet = await fetch_sheet(sheet_id)
        author = await current_user()
        existing = await backend.get("/comments/cell", sheet_id=sheet_id, row=row, col=col)
        roots: list[dict[str, Any]] = existing.get("comments") or []
        payload: dict[str, Any] = {
            "workbook_id": sheet["workbook_id"], "sheet_id": sheet_id,
            "user_id": author["id"], "content": text,
            # One cell: the range ends where it starts. cell_ref is sent as the single address so the
            # backend does not build 'C7:C7' from the end coordinates (the grid places the marker by it).
            "row_start": row, "col_start": col, "row_end": row, "col_end": col,
            "cell_ref": cell_a1(row, col),
            "parent_comment_id": roots[0]["id"] if roots else None,
        }
        if roots:
            payload["cell_ref"] = roots[0].get("cell_ref") or payload["cell_ref"]
        created = await backend.post("/comments", json=payload)
        return {
            **evidence.comment_view(created, {author["id"]: author}, sheet["name"]),
            "added_to_existing_thread": bool(roots),
        }

    @mcp.tool(annotations=destructive("Resolve Comment"))
    async def resolve_comment(comment_id: int) -> dict[str, Any]:
        """Mark a comment thread as resolved (the thread's "Resolve thread" action).

        Pass the id of the thread's first comment (the one with no parent).
        """
        return await _toggle(comment_id, "resolve")

    @mcp.tool(annotations=destructive("Unresolve Comment"))
    async def unresolve_comment(comment_id: int) -> dict[str, Any]:
        """Reopen a resolved comment thread (the thread's "Reopen thread" action)."""
        return await _toggle(comment_id, "unresolve")
