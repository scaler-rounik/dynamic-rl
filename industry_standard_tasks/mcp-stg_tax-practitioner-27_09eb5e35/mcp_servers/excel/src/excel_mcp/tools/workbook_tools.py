"""Workbook-level tools: discovery, create, rename, duplicate."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import evidence
from excel_mcp.a1 import Rect, col_letter
from excel_mcp.client import backend, workbook_ref
from excel_mcp.errors import BackendError, ExcelToolError
from excel_mcp.identity import current_user, newer_ui, person, user_directory
from excel_mcp.model import (
    LARGE_SHEET_CELLS,
    fetch_cell_window,
    fetch_sheet_cells,
    fetch_workbook_full,
    parse_metadata,
    sheet_extent,
)
from excel_mcp.tools._common import additive, destructive, read_only, require_text

# A large sheet's summary lists at most this many hidden row numbers (and says how many there are).
HIDDEN_LISTED: int = 500
# What the app's "Create a Copy" never carries over, whatever the original holds.
NOT_COPIED: tuple[str, ...] = (
    "column widths", "row heights", "cell notes", "comments", "conditional-formatting rules",
    "named ranges", "shares", "version history",
)


async def folder_paths() -> dict[int, str]:
    """Folder id -> its path on the home page, e.g. 'Advisory clients / Kestrel Cycling'."""
    rows: list[dict[str, Any]] = []
    skip: int = 0
    while True:
        page = await backend.get("/folders", skip=skip, limit=1000)
        batch: list[dict[str, Any]] = (page or {}).get("folders") or []
        rows.extend(batch)
        skip += len(batch)
        if len(batch) < 1000:
            break
    by_id: dict[int, dict[str, Any]] = {int(f["id"]): f for f in rows}

    def path(folder_id: int, seen: tuple[int, ...] = ()) -> str:
        folder = by_id.get(folder_id)
        if folder is None or folder_id in seen:
            return ""
        parent: Any = folder.get("parent_folder_id")
        prefix: str = path(int(parent), seen + (folder_id,)) if parent is not None else ""
        return f"{prefix} / {folder.get('name')}" if prefix else str(folder.get("name"))

    return {folder_id: path(folder_id) for folder_id in by_id}


def workbook_summary(
    wb: dict[str, Any],
    users: dict[int, dict[str, Any]] | None = None,
    folders: dict[int, str] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": wb["id"], "title": wb.get("title"), "owner_id": wb.get("owner_id"),
        "folder_id": wb.get("folder_id"), "active_sheet_id": wb.get("active_sheet_id"),
        "created_at": wb.get("created_at"), "updated_at": wb.get("updated_at"),
        "last_accessed_at": wb.get("last_accessed_at"),
    }
    if users is not None:
        out["owner"] = person(users, wb.get("owner_id"))
    if folders is not None and wb.get("folder_id") is not None:
        out["folder"] = folders.get(int(wb["folder_id"]))
    return out


def sheet_summary(sheet: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = parse_metadata(sheet.get("metadata_json"))
    return {
        "id": sheet["id"], "name": sheet["name"], "sheet_index": sheet["sheet_index"],
        "is_hidden": bool(sheet.get("is_hidden")), "is_protected": bool(sheet.get("is_protected")),
        "frozen_rows": sheet.get("frozen_rows", 0), "frozen_cols": sheet.get("frozen_cols", 0),
        "objects": {
            "tables": [t.get("name") for t in meta.get("tables") or []],
            "pivot_tables": [p.get("name") for p in meta.get("pivotTables") or []],
            "charts": len(meta.get("charts") or []),
            "slicers": len(meta.get("slicers") or []),
            "shapes": len(meta.get("shapes") or []),
        },
    }


async def sheet_sizes(sheet_id: str, rows: int | None = None) -> tuple[dict[int, Any], dict[int, Any]]:
    """A sheet's row and column metadata (heights, widths, hidden flags) without its cells:
    read along column A (every row's metadata) and along row 1 (every column's)."""
    if rows is None:
        rows, _cols = await sheet_extent(sheet_id)
    along_rows = await fetch_cell_window(sheet_id, 0, max(rows - 1, 0), 0, 0, include_formats=False)
    along_cols = await fetch_cell_window(sheet_id, 0, 0, 0, 16_383, include_formats=False)
    return (
        {int(k): v for k, v in (along_rows.get("row_metadata") or {}).items()},
        {int(k): v for k, v in (along_cols.get("col_metadata") or {}).items()},
    )


async def sheet_contents(sheet: dict[str, Any]) -> dict[str, Any]:
    """What a sheet's tab shows at a glance: its size, the rows and columns hidden, the filter.

    Notes, comment threads and conditional-formatting rules are not counted here: the app shows
    them cell by cell on the grid (read_cells), in the comments pane and in Manage Rules.
    """
    sheet_id: str = sheet["id"]
    meta: dict[str, Any] = parse_metadata(sheet.get("metadata_json"))
    rows, cols = await sheet_extent(sheet_id)
    out: dict[str, Any]
    if rows * cols > LARGE_SHEET_CELLS:
        # Too large to read every cell for a summary: the extent, and the hidden rows / columns
        # from the row and column metadata (read along column A, and along row 1).
        row_meta, col_meta = await sheet_sizes(sheet_id, rows)
        hidden_list: list[int] = list(evidence.hidden_rows(meta, row_meta))
        out = {
            "used_range": Rect(0, rows - 1, 0, max(cols - 1, 0)).a1(), "cells": None, "formulas": None,
            "large_sheet": f"{rows} rows x {cols} columns; cells not counted (read_cells reads it in pages)",
            "hidden_rows": [row + 1 for row in hidden_list[:HIDDEN_LISTED]],
            "hidden_columns": [col_letter(col) for col in evidence.hidden_cols(meta, col_meta)],
        }
        if len(hidden_list) > HIDDEN_LISTED:
            out["hidden_rows_total"] = len(hidden_list)
    else:
        viewport = await fetch_sheet_cells(sheet_id, include_formats=False)
        filled = [(c["row"], c["col"]) for c in viewport.get("cells") or []
                  if c.get("value") not in (None, "") or c.get("formula")]
        used: str | None = None
        if filled:
            used = Rect(min(r for r, _ in filled), max(r for r, _ in filled),
                        min(c for _, c in filled), max(c for _, c in filled)).a1()
        row_meta = {int(k): v for k, v in (viewport.get("row_metadata") or {}).items()}
        col_meta = {int(k): v for k, v in (viewport.get("col_metadata") or {}).items()}
        hidden = evidence.hidden_rows(meta, row_meta)
        out = {
            "used_range": used, "cells": len(filled),
            "formulas": sum(1 for c in viewport.get("cells") or [] if c.get("formula")),
            "hidden_rows": [row + 1 for row in hidden],
            "hidden_columns": [col_letter(col) for col in evidence.hidden_cols(meta, col_meta)],
        }
    flt = evidence.filter_view(meta)
    if flt is not None:
        out["filter"] = flt
    if meta.get("tabColor"):
        out["tab_color"] = meta["tabColor"]
    return out


async def _all_workbooks(owner: int | None = None, folder_id: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip: int = 0
    while True:
        page = await backend.get("/workbooks", owner_id=owner, folder_id=folder_id, skip=skip, limit=1000)
        batch: list[dict[str, Any]] = page.get("workbooks") or []
        rows.extend(batch)
        skip += len(batch)
        if not batch or skip >= int(page.get("total", 0)):
            return rows


async def _count(path: str, key: str) -> int:
    page = await backend.get(path, limit=1000)
    return int((page or {}).get("total", len((page or {}).get(key) or [])))


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Check Backend Connection"))
    async def check_backend_connection() -> dict[str, Any]:
        """See the workspace's current date and time, who you are acting as, and that the app answers.

        The workspace has its own current date, which is not the terminal's clock: `current_date`
        and `current_time` are what this app treats as "now". It is the date TODAY() and NOW() give
        in formulas and the date stamped on everything you create or change, so use it wherever a
        deliverable needs "today". `current_user` is the account every change made through these
        tools is attributed to. Also use it to diagnose failing calls (`status`, `database`).
        """
        health = await backend.get("/health")
        stamp: str = str(health.get("timestamp") or "")
        return {
            "status": health.get("status"), "database": health.get("database"),
            "current_date": stamp[:10] or None, "current_time": stamp or None,
            "backend_time": health.get("timestamp"),
            "current_user": await current_user(),
        }

    @mcp.tool(annotations=read_only("List Workbooks"))
    async def list_workbooks(
        search: str | None = None,
        folder_id: int | None = None,
        only_mine: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List workbooks (the home page list), most recently opened first.

        Use this first to find a workbook id. `search` filters by a case-insensitive
        substring of the title. `folder_id` limits the list to one folder (each entry shows
        its folder path). `only_mine` keeps only workbooks the current user owns, which is
        what the home page shows. Deleted workbooks are not listed. At most `limit` (default
        100) are returned per call: `total` is how many match, and when `has_more` is true
        call again with `offset` set to `next_offset` for the rest.
        """
        users = await user_directory()
        owner: int | None = (await current_user())["id"] if only_mine else None
        rows = await _all_workbooks(owner, folder_id)
        if search:
            needle: str = search.strip().lower()
            rows = [wb for wb in rows if needle in str(wb.get("title") or "").lower()]
        folders = await folder_paths()
        total: int = len(rows)
        start: int = max(0, offset)
        page = rows[start:start + max(1, limit)]
        out: dict[str, Any] = {
            "total": total, "returned": len(page), "offset": start,
            "has_more": start + len(page) < total,
            "workbooks": [workbook_summary(wb, users, folders) for wb in page],
        }
        if out["has_more"]:
            out["next_offset"] = start + len(page)
        return out

    @mcp.tool(annotations=read_only("Get Workbook"))
    async def get_workbook(workbook_id: str) -> dict[str, Any]:
        """Get one workbook with all of its sheets (visible and hidden), in tab order.

        Each sheet lists its id, name, tab index, hidden/protected flags, frozen panes, the
        tables / PivotTables / charts / slicers / shapes on it, and under `contents` what its
        tab shows at a glance: used range, number of cells and formulas, the row numbers and
        column letters that are hidden, and the filter. The workbook itself shows its owner,
        folder, how many people it is shared with, its share links and its named ranges.
        A workbook usually has several sheets: read every one that matters with read_cells,
        not only the first.

        This is the workbook as it opens, not what sits behind a click: cell notes and
        comments show as markers on their cells in read_cells and their text is read with
        list_notes / list_comments; the cells of hidden rows with read_cells
        (include_hidden=true); conditional-formatting rules with
        list_conditional_formatting_rules (Home > Conditional Formatting > Manage Rules).
        """
        wb = await fetch_workbook_full(workbook_id)
        users, folders, shares, links, names = await asyncio.gather(
            user_directory(), folder_paths(),
            _count(f"/shares/workbook/{workbook_ref(workbook_id)}", "shares"),
            _count(f"/links/workbook/{workbook_ref(workbook_id)}", "links"),
            _count(f"/named-ranges/workbook/{workbook_ref(workbook_id)}", "named_ranges"),
        )
        gate = asyncio.Semaphore(6)

        async def describe(sheet: dict[str, Any]) -> dict[str, Any]:
            async with gate:
                return {**sheet_summary(sheet), "contents": await sheet_contents(sheet)}

        sheets = await asyncio.gather(*(describe(s) for s in wb["sheets"]))
        return {
            **workbook_summary(wb, users, folders),
            "shared_with": shares, "share_links": links, "named_ranges": names,
            "sheet_count": len(sheets), "sheets": list(sheets),
        }

    @mcp.tool(annotations=read_only("List Users"))
    async def list_users(search: str | None = None) -> dict[str, Any]:
        """List the app's users, or search them by name or email.

        Use this to find the user id / email for sharing a workbook, and to see which
        account is the current user (`current_user_id`).
        """
        if search and search.strip():
            page = await backend.get("/users/search", query=search.strip(), limit=1000)
        else:
            page = await backend.get("/users", limit=1000)
        users = [
            {"id": u["id"], "email": u["email"], "name": u.get("name")}
            for u in page.get("users") or [] if not u.get("is_deleted")
        ]
        return {"total": len(users), "current_user_id": (await current_user())["id"], "users": users}

    @mcp.tool(annotations=read_only("List Folders"))
    async def list_folders() -> dict[str, Any]:
        """List the folders workbooks are filed in on the home page, with their paths.

        Each folder has its id (usable as `folder_id` in list_workbooks), name, parent and
        the number of workbooks directly inside it.
        """
        paths = await folder_paths()
        counts: dict[int, int] = {}
        for wb in await _all_workbooks():
            if wb.get("folder_id") is not None:
                counts[int(wb["folder_id"])] = counts.get(int(wb["folder_id"]), 0) + 1
        folders = [
            {"id": folder_id, "path": path, "name": path.split(" / ")[-1], "workbooks": counts.get(folder_id, 0)}
            for folder_id, path in sorted(paths.items(), key=lambda kv: kv[1].lower())
        ]
        return {"total": len(folders), "folders": folders}

    @mcp.tool(annotations=destructive("Move Workbook to Folder"))
    async def move_workbook_to_folder(
        workbook_id: str,
        folder_id: int | None = None,
        new_folder_name: str | None = None,
    ) -> dict[str, Any]:
        """File one of your workbooks in a folder on the home page, or take it out of its folder.

        As the home page does it: the workbook's menu > Move to > a folder, or "No folder".
        - `folder_id`: one of your folders (list_folders).
        - `new_folder_name`: make a new folder first (the folder list's "New folder"), then
          file the workbook in it.
        - neither: take the workbook out of its folder (it stays under All workbooks).
        Only workbooks you own are on your home page, so only those can be moved, and only
        into folders you own.
        """
        if folder_id is not None and new_folder_name is not None:
            raise ExcelToolError("Pass folder_id or new_folder_name, not both.")
        if not await newer_ui():
            raise ExcelToolError(
                "This build of the app has no folder actions on its home page: a workbook cannot be "
                "filed in a folder here."
            )
        me: int = (await current_user())["id"]
        wb = await fetch_workbook_full(workbook_id)
        if wb.get("owner_id") != me:
            raise ExcelToolError(
                f"workbook_id: '{wb.get('title')}' belongs to someone else; only your own workbooks are "
                "on your home page, so only those can be filed in folders."
            )
        mine: dict[int, dict[str, Any]] = {}
        skip: int = 0
        while True:
            page = await backend.get("/folders", owner_id=me, skip=skip, limit=100)
            batch: list[dict[str, Any]] = (page or {}).get("folders") or []
            mine.update({int(f["id"]): f for f in batch if not f.get("is_deleted")})
            skip += len(batch)
            if not batch or skip >= int((page or {}).get("total", 0)):
                break
        created: dict[str, Any] | None = None
        target: int | None = folder_id
        if new_folder_name is not None:
            name: str = require_text(new_folder_name, "new_folder_name", 512)
            created = await backend.post("/folders", json={"name": name, "owner_id": me})
            target = int(created["id"])
        elif folder_id is not None and folder_id not in mine:
            raise ExcelToolError(
                f"folder_id: you have no folder with id {folder_id}. Use list_folders, or pass "
                "new_folder_name to make one."
            )
        previous: Any = wb.get("folder_id")
        if previous == target:
            updated: dict[str, Any] = wb
        else:
            updated = await backend.patch(f"/workbooks/{workbook_ref(workbook_id)}", json={"folder_id": target})
        folders = await folder_paths()
        out: dict[str, Any] = {
            **workbook_summary(updated, folders=folders),
            "previous_folder": folders.get(int(previous)) if previous is not None else None,
            "moved": previous != target,
        }
        if created is not None:
            out["created_folder"] = {"id": created["id"], "name": created.get("name")}
        return out

    @mcp.tool(annotations=additive("Create Workbook"))
    async def create_workbook(title: str | None = None) -> dict[str, Any]:
        """Create a new blank workbook, as the home page's "Create blank workbook" button does.

        The workbook is owned by the current user and starts with one sheet named "Sheet1".
        Leave `title` empty to get the UI's automatic name: "Book", then "Book 2", "Book 3"...
        Returns the new workbook id and its default sheet id.
        """
        owner: int = (await current_user())["id"]
        name: str = (title or "").strip()
        if not name and await newer_ui():
            # The pinned UI lets the backend pick the name (auto_title), across every workbook
            # the user owns rather than the page of recent ones it holds.
            created = await backend.post("/workbooks", json={"auto_title": True, "owner_id": owner})
            return {**workbook_summary(created), "default_sheet_id": created.get("active_sheet_id")}
        if not name:
            numbers: list[int] = []
            for wb in await _all_workbooks(owner):
                existing: str = str(wb.get("title") or "")
                if existing.startswith("Book"):
                    rest: str = existing.replace("Book", "", 1).strip() or "1"
                    numbers.append(int(rest) if rest.isdigit() else 1)
            name = "Book" if not numbers else f"Book {max(numbers) + 1}"
        created = await backend.post("/workbooks", json={"title": name, "owner_id": owner})
        return {**workbook_summary(created), "default_sheet_id": created.get("active_sheet_id")}

    @mcp.tool(annotations=destructive("Rename Workbook"))
    async def rename_workbook(workbook_id: str, title: str) -> dict[str, Any]:
        """Rename a workbook (editing the title in the document header).

        `title` must not be empty; surrounding whitespace is trimmed, as in the UI.
        """
        name: str = require_text(title, "title", 512)
        try:
            updated = await backend.patch(f"/workbooks/{workbook_ref(workbook_id)}", json={"title": name})
        except BackendError as exc:
            if exc.status == 404:
                raise ExcelToolError(f"workbook_id: no workbook with id '{workbook_id}'.") from exc
            raise
        return workbook_summary(updated)

    @mcp.tool(annotations=destructive("Delete Workbook"))
    async def delete_workbook(workbook_id: str) -> dict[str, Any]:
        """Delete a workbook from the home page list (the workbook's "Delete" action).

        The whole workbook - every sheet in it - disappears from list_workbooks and can no
        longer be opened; the app keeps the row marked as deleted by the current user.
        Use it to remove a workbook you created by mistake, for example a second copy
        carrying the same title. There is no tool to bring a deleted workbook back.
        """
        wb = await fetch_workbook_full(workbook_id)
        if wb.get("is_deleted"):
            raise ExcelToolError(f"workbook_id: workbook '{wb.get('title')}' is already deleted.")
        actor: int = (await current_user())["id"]
        removed = await backend.post(f"/workbooks/{workbook_ref(workbook_id)}/delete", deleted_by=actor)
        return {
            "deleted": True, "workbook_id": workbook_id, "title": removed.get("title"),
            "sheets_removed_from_view": [s["name"] for s in wb["sheets"]],
        }

    @mcp.tool(annotations=additive("Duplicate Workbook"))
    async def duplicate_workbook(workbook_id: str, new_title: str | None = None) -> dict[str, Any]:
        """Create a copy of a workbook with all its sheets and cells (File > Create a Copy).

        `new_title` is the copy's file name; when omitted the backend names it
        "<original title> - Copy". The original workbook is not changed and the copy
        belongs to the current user, in the same folder.

        As in the app, the copy carries every sheet with its cells, formulas, cell
        formatting, data-validation rules, frozen panes and the tables / charts / slicers /
        PivotTables stored on the sheet. A copy never carries column widths and row heights,
        cell notes, comments, conditional-formatting rules, named ranges, shares or version
        history (`not_copied` names these kinds). `source_layout` says how many custom column
        widths, row heights, named ranges and shares the original has, so you can re-create
        what the copy needs (set_column_width, set_row_height, share_workbook); notes and
        comments are re-created with set_note / create_comment after reading them on the
        original (list_notes, list_comments). There is no tool that creates
        conditional-formatting rules or named ranges.
        """
        title: str | None = (new_title or "").strip() or None
        source = await fetch_workbook_full(workbook_id)
        owner: int = (await current_user())["id"]
        created = await backend.post(f"/workbooks/{workbook_ref(workbook_id)}/duplicate", new_title=title, new_owner_id=owner)
        full = await fetch_workbook_full(created["id"])
        shares, names = await asyncio.gather(
            _count(f"/shares/workbook/{workbook_ref(workbook_id)}", "shares"),
            _count(f"/named-ranges/workbook/{workbook_ref(workbook_id)}", "named_ranges"),
        )
        widths = heights = 0
        for sheet in source["sheets"]:
            row_meta, col_meta = await sheet_sizes(sheet["id"])
            widths += sum(1 for m in col_meta.values() if m.get("width") is not None)
            heights += sum(1 for m in row_meta.values() if m.get("height") is not None)
        return {
            **workbook_summary(created), "copied_from": workbook_id,
            "sheets": [{"id": s["id"], "name": s["name"]} for s in full["sheets"]],
            "not_copied": list(NOT_COPIED),
            "source_layout": {
                "column_widths": widths, "row_heights": heights, "named_ranges": names, "shares": shares,
            },
        }
