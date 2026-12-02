"""Reading, searching, editing and clearing cells."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from excel_mcp import cfdisplay, evidence
from excel_mcp.a1 import Rect, cell_a1, col_letter, parse_cell, parse_range
from excel_mcp.cellcodec import Cell, cell_from_response, input_text, ordered_format, value_to_text
from excel_mcp.dates import date_display
from excel_mcp.editing import NeedsComputedValue, commit_input
from excel_mcp.errors import ExcelToolError
from excel_mcp.formula import FormulaError
from excel_mcp.identity import user_directory
from excel_mcp.model import (
    LARGE_SHEET_CELLS,
    VIEWPORT_WINDOW_ROWS,
    SheetModel,
    apply_build_rules,
    fetch_cell_window,
    fetch_sheet,
    fetch_workbook_full,
    sheet_extent,
)
from excel_mcp.tools._common import destructive, read_only

MAX_READ_CELLS: int = 5000
# find_cells reads a sheet in blocks of this many rows.
FIND_WINDOW_ROWS: int = 5000
builtins_range = range
MAX_WRITE_CELLS: int = 5000

CellInput = str | int | float | bool | None


class ComputedResult(BaseModel):
    """The result of one formula of a block, for a formula this server cannot work out itself."""

    cell: str = Field(description="A1 address of the formula cell inside the block, e.g. 'E5'")
    value: CellInput = Field(description="What the formula evaluates to; stored as the cell's cached result")


_NO_LIVE: Any = object()


def _stored_value(cell: Cell) -> Any:
    value: Any = cell.v
    if cell.f:
        value = cell.calc_value()
        if isinstance(value, FormulaError):
            value = value.code
    return value


def _differs(stored: Any, live: Any) -> bool:
    if isinstance(stored, bool) or isinstance(live, bool):
        return stored is not live
    if isinstance(stored, (int, float)) and isinstance(live, (int, float)):
        return abs(float(stored) - float(live)) > 1e-9 * max(1.0, abs(float(stored)), abs(float(live)))
    if stored in (None, "") and live in (None, ""):
        return False
    return stored != live


def current_value(cell: Cell, live: Any = _NO_LIVE) -> tuple[Any, Any, bool]:
    """``(value, stored, stale)``: what the app shows, what the database holds, whether they differ."""
    stored: Any = _stored_value(cell)
    stale: bool = cell.f is not None and live is not _NO_LIVE and _differs(stored, live)
    if not stale:
        return stored, stored, False
    # 15 significant digits, as a spreadsheet shows a number (hides binary float noise)
    return (float(f"{live:.15g}") if isinstance(live, float) else live), stored, True


def describe_cell(cell: Cell, with_format: bool, live: Any = _NO_LIVE) -> dict[str, Any]:
    """One cell for a read tool.

    ``live`` is the formula's freshly calculated result (see ``SheetModel.live_formula_values``);
    when it differs from the result stored in the database the fresh one is reported as
    ``value`` and the stored one as ``stored_value``.
    """
    value, stored, stale = current_value(cell, live)
    out: dict[str, Any] = {"cell": cell_a1(cell.row, cell.col), "value": value}
    if cell.f:
        out["formula"] = cell.f
    if stale:
        out["stored_value"] = stored
    display: str | None = cell.current_display(value if cell.f else None)
    if not display:
        # a date written as a number: the text the grid draws for the fixed date formats
        display = date_display(value, cell.fmt)
    if display and display != value_to_text(value):
        out["display"] = display
    if cell.hl:
        out["hyperlink"] = cell.hl
    if cell.dv:
        out["validation"] = cell.dv
    if with_format:
        fmt = ordered_format(cell)
        fmt.pop("data_validation", None)
        if fmt:
            out["format"] = fmt
    return out


def _matcher(query: str, match_case: bool, entire: bool) -> Callable[[Any], bool]:
    """The Find dialog's test (``useFindReplace.matchesSearch``): substring or whole cell, with ? and * wildcards."""
    needle: str = query if match_case else query.lower()
    pattern: re.Pattern[str] | None = None
    if "?" in needle or "*" in needle:
        body: str = re.sub(r"[.+^${}()|\[\]\\]", lambda m: "\\" + m.group(0), needle).replace("?", ".").replace("*", ".*")
        pattern = re.compile(f"^{body}$" if entire else body)

    def hit(text: Any) -> bool:
        hay: str = str(text or "") if match_case else str(text or "").lower()
        if pattern is not None:
            return pattern.search(hay) is not None
        return (hay == needle) if entire else (needle in hay)

    return hit


def _share_formats(described: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Move each cell's ``format`` object into one table; the cell keeps its ``format_id``."""
    ids: dict[str, str] = {}
    table: dict[str, dict[str, Any]] = {}
    for entry in described:
        fmt = entry.pop("format", None)
        if not fmt:
            continue
        key: str = json.dumps(fmt, sort_keys=True, default=str)
        if key not in ids:
            ids[key] = f"f{len(ids) + 1}"
            table[ids[key]] = fmt
        entry["format_id"] = ids[key]
    return table


def _find_in(
    cells: list[Cell], sheet: dict[str, Any], hit: Callable[[Any], bool], search_formulas: bool,
    matches: list[dict[str, Any]],
) -> None:
    """Find's test on each cell, in row then column order (value, displayed text, formula)."""
    for cell in sorted(cells, key=lambda c: (c.row, c.col)):
        texts = [value_to_text(cell.v)]
        shown_text = cell.current_display()
        if shown_text:
            texts.append(shown_text)
        if search_formulas and cell.f:
            texts.append(cell.f)
        if any(hit(text) for text in texts):
            matches.append({"sheet_id": sheet["id"], "sheet_name": sheet["name"], **describe_cell(cell, False)})


def rect_or(rect: Rect | None, used: Rect | None) -> Rect | None:
    return rect or used


async def _read_window(
    sheet_id: str, rect: Rect | None, rows_total: int, cols_total: int, with_format: bool,
) -> tuple[SheetModel, Rect, bool]:
    """A large sheet: read only the rows of the requested block that one reply can carry.

    Rows are read in blocks sized to the block's width until more cells than a reply holds are
    in hand or the block ends. Returns the model of those rows, the rows / columns read, and
    whether rows of the block remain unread.
    """
    info = await fetch_sheet(sheet_id)
    box: Rect = rect or Rect(0, max(rows_total - 1, 0), 0, max(cols_total - 1, 0))
    last_row: int = min(box.end_row, max(rows_total - 1, 0))
    last_col: int = min(box.end_col, max(cols_total - 1, 0))
    first_col: int = min(box.start_col, last_col)
    width: int = max(1, last_col - first_col + 1)
    step: int = max(20, min(VIEWPORT_WINDOW_ROWS, (MAX_READ_CELLS * 11 // 10) // width + 1))
    merged: dict[str, Any] = {"cells": [], "row_metadata": {}, "col_metadata": {}, "formats": {}}
    held: int = 0
    read_to: int = box.start_row - 1
    while read_to < last_row and held <= MAX_READ_CELLS:
        top: int = read_to + 1
        bottom: int = min(last_row, top + step - 1)
        part = await fetch_cell_window(sheet_id, top, bottom, first_col, last_col, include_formats=True)
        for key in ("row_metadata", "col_metadata", "formats"):
            merged[key].update(part[key])
        merged["cells"].extend(part["cells"])
        got: int = sum(1 for c in part["cells"] if with_format or c.get("value") not in (None, "")
                       or c.get("formula") or c.get("dv"))
        held += got
        read_to = bottom
        if got * 4 < MAX_READ_CELLS:
            # sparse rows (a far-away stray cell makes the extent large): take longer strides
            step = min(VIEWPORT_WINDOW_ROWS, step * 4)
    await apply_build_rules()
    model = SheetModel(info, merged)
    window = Rect(box.start_row, max(read_to, box.start_row), first_col, last_col)
    return model, window, read_to < last_row


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Read Cells"))
    async def read_cells(
        sheet_id: str,
        range: str | None = None,
        include_formatting: bool = False,
        include_annotations: bool = False,
        include_hidden: bool = False,
        inline_formats: bool = False,
    ) -> dict[str, Any]:
        """Read a sheet's grid as the app shows it: values, formulas, validation rules, and markers for notes and comments.

        `range` is A1 notation ('A1:D20' or a single cell); omit it to read the whole used
        area. Works on any sheet of a workbook, not only the first tab (get_workbook lists
        the sheet ids). Only stored (non-empty or formatted) cells are returned, each with
        its A1 address, typed value (number / text / boolean) and `formula` when it has one.
        At most 5000 cells are returned per call: when `truncated` is true the reply stops
        at a whole row and `next_range` is the range to read next.

        Hidden rows and columns are not on the grid, so their cells are not in the reply:
        `hidden_rows` lists the row numbers that are not shown (hidden by Hide, or left out
        by the sheet's filter, see `filter`) and `hidden_columns` the column letters - the
        gaps you see in the row and column headers. Pass `include_hidden=true` to read
        those cells too (what Unhide would show, without changing the sheet); each then
        carries `row_hidden` / `column_hidden`.

        Notes and comments are marked the way the grid marks them: a cell carrying a note
        has `has_note` (the corner marker), one carrying a comment thread has `has_comment`.
        The marker is not the text. Read the text with list_notes (Review > Notes > Show All
        Notes) and list_comments (Review > Show Comments; replies and resolved threads
        included), or pass `include_annotations=true` to get the notes and comment threads
        of the range in this reply.

        `include_formatting=true` adds font, fill, alignment, number format and borders,
        plus custom row heights, column widths and frozen panes. Many cells share one
        format, so each cell carries a `format_id` and `formats` holds every format once;
        `inline_formats=true` puts the whole format object on each cell instead (far
        larger). A cell that the grid currently draws differently from its own format - a
        colour painted by conditional formatting, a colour scale, a data bar, an icon - also
        has `shown`, with what is drawn instead. That is all a cell read says about conditional
        formatting: the rules themselves (range, condition, format, on or off) are in
        Home > Conditional Formatting > Manage Rules, read with
        list_conditional_formatting_rules.

        A formula cell's `value` is its current result, calculated the way the app does
        when the workbook is opened. The app only re-saves formulas on the sheet that was
        edited, so a formula that depends on another sheet can have an out-of-date result
        in the database; such a cell also carries `stored_value` (the saved result) and
        the reply lists them under `stale_stored_values`. `display` is the formatted text
        the grid shows for the cell (e.g. '22,039.80', or '8/18/2026' for a number in a
        date format); it is omitted when it is the value itself or is not known.

        Very large sheets (their cells span more than 50,000 rows x columns; some sheets of this
        workspace hold over a million cells) are read a page at a time: only the rows of the
        reply are read, `large_sheet` says so, `next_range` continues, formula cells show the
        result saved in the workbook and conditional-formatting colours are not worked out.
        Read a large sheet in ranges (e.g. its header row, then the rows you need) rather than
        page by page through all of it; find_cells locates values anywhere in it.
        """
        rect: Rect | None = parse_range(range) if range else None
        rows_total, cols_total = await sheet_extent(sheet_id)
        window: Rect | None = None          # the rows read, when the sheet is too large to read whole
        more_rows: bool = False
        if rows_total * cols_total > LARGE_SHEET_CELLS:
            model, window, more_rows = await _read_window(sheet_id, rect, rows_total, cols_total, include_formatting)
            used = Rect(0, rows_total - 1, 0, max(cols_total - 1, 0))
            whole = Rect(0, max(rows_total - 1, 0), 0, max(cols_total - 1, 0))
            if (not more_rows and window.start_row == 0 and window.end_row >= whole.end_row
                    and window.start_col == 0 and window.end_col >= whole.end_col and len(model.cells) <= LARGE_SHEET_CELLS):
                # a sparse sheet (a stray far cell made its extent large): it was read whole after all
                window = None
                used = model.used_range()
        else:
            model = await SheetModel.load(sheet_id)
            used = model.used_range()
        hidden = evidence.hidden_rows(model.meta, model.row_meta)
        hidden_columns = set(evidence.hidden_cols(model.meta, model.col_meta))

        def on_view(row: int, col: int) -> bool:
            return include_hidden or (row not in hidden and col not in hidden_columns)

        def wanted(row: int, col: int) -> bool:
            return ((rect is None or rect.contains(row, col)) and on_view(row, col)
                    and (window is None or window.contains(row, col)))

        notes = [n for n in await evidence.fetch_notes(sheet_id) if rect is None or rect.contains(n["row"], n["col"])]
        comments = await evidence.fetch_comments(sheet_id=sheet_id)
        roots = [c for c in comments if c.get("parent_comment_id") is None
                 and (rect is None or rect.contains(c["row_start"], c["col_start"]))]
        note_cells = {(n["row"], n["col"]) for n in notes}
        comment_cells = {(c["row_start"], c["col_start"]) for c in roots}

        rules: list[dict[str, Any]] = await evidence.fetch_rules(sheet_id) if include_formatting else []
        rules_unpainted: bool = window is not None and bool(rules)
        if window is not None:
            rules = []          # colours a rule paints depend on cells this read does not hold
        chosen: dict[tuple[int, int], Cell] = {
            key: c for key, c in model.cells.items()
            if wanted(*key) and (include_formatting or not c.is_blank() or c.dv)
        }
        live: dict[tuple[int, int], Any] = {}
        if window is None and any(c.f for c in (model.cells.values() if rules else chosen.values())):
            live = await model.live_formula_values()

        painted: dict[tuple[int, int], dict[str, Any]] = {}
        painted_complete: bool = True
        if rules:
            seen: dict[tuple[int, int], tuple[Any, str]] = {}
            for key, c in model.cells.items():
                value, _stored, _stale = current_value(c, live.get(key, _NO_LIVE))
                seen[key] = (value, c.current_display(value if c.f else None) or date_display(value, c.fmt) or "")
            painted, painted_complete = cfdisplay.painted(rules, seen)
            # an empty cell that a rule paints is drawn on the grid as well
            box: Rect | None = rect or used
            for key in painted:
                if key not in chosen and wanted(*key) and box is not None and box.contains(*key):
                    chosen[key] = model.cells.get(key) or Cell(row=key[0], col=key[1])
        # ... and so is the marker of a note or a comment on an empty cell
        for key in note_cells | comment_cells:
            if key not in chosen and wanted(*key):
                chosen[key] = model.cells.get(key) or Cell(row=key[0], col=key[1])

        ordered: list[Cell] = [chosen[key] for key in sorted(chosen)]
        shown_cells: list[Cell] = ordered[:MAX_READ_CELLS]
        next_range: str | None = None
        if len(ordered) > MAX_READ_CELLS:
            last_row: int = shown_cells[-1].row
            if ordered[MAX_READ_CELLS].row == last_row and shown_cells[0].row < last_row:
                shown_cells = [c for c in shown_cells if c.row < last_row]      # stop at a whole row
            bound: Rect | None = rect or used
            resume: int = shown_cells[-1].row + 1
            if bound is not None and ordered[len(shown_cells)].row >= resume:
                next_range = Rect(resume, max(bound.end_row, ordered[-1].row),
                                  min(bound.start_col, min(c.col for c in ordered)),
                                  max(bound.end_col, max(c.col for c in ordered))).a1()

        described: list[dict[str, Any]] = []
        for c in shown_cells:
            entry = describe_cell(c, include_formatting, live.get((c.row, c.col), _NO_LIVE))
            if c.row in hidden:
                entry["row_hidden"] = True
            if c.col in hidden_columns:
                entry["column_hidden"] = True
            if (c.row, c.col) in note_cells:
                entry["has_note"] = True
            if (c.row, c.col) in comment_cells:
                entry["has_comment"] = True
            drawn = cfdisplay.shown_view(painted[(c.row, c.col)], c.fmt) if (c.row, c.col) in painted else {}
            if drawn:
                entry["shown"] = drawn
            described.append(entry)
        if window is not None and more_rows and len(ordered) <= len(described) and rect_or(rect, used) is not None:
            bound = rect_or(rect, used)
            assert bound is not None
            next_range = Rect(window.end_row + 1, bound.end_row, window.start_col, window.end_col).a1()
        result: dict[str, Any] = {
            "sheet_id": sheet_id, "sheet_name": model.name,
            "range": rect.a1() if rect else (used.a1() if used else None),
            "used_range": used.a1() if used else None,
            "cell_count": len(ordered), "returned": len(described),
            "truncated": len(ordered) > len(described) or more_rows,
        }
        if window is not None:
            result["large_sheet"] = (
                f"This sheet's cells span {rows_total} rows x {cols_total} columns, so only rows "
                f"{window.start_row + 1}-{window.end_row + 1} were read for this reply: `cell_count` counts "
                "the cells of those rows, `used_range` is the sheet's whole extent and formula cells "
                "show the result saved in the workbook."
                + (" Read further with `next_range`." if result["truncated"] else "")
            )
        if result["truncated"]:
            result["next_range"] = next_range
            if next_range is None:
                result["truncated_note"] = "One row holds more cells than a reply can carry: read it in narrower column ranges."
        result["cells"] = described
        stale = [c["cell"] for c in described if "stored_value" in c]
        if stale:
            result["stale_stored_values"] = stale
            result["note"] = (
                "The listed formula cells show their current result in `value`; the result saved in "
                "the database (`stored_value`) is older because the app re-saves a formula only "
                "when its own sheet is edited."
            )
        result["hidden_rows"] = [
            r + 1 for r in hidden if (rect is None or rect.start_row <= r <= rect.end_row)
            and (window is None or window.start_row <= r <= window.end_row)
        ]
        result["hidden_columns"] = [
            col_letter(c) for c in sorted(hidden_columns) if rect is None or rect.start_col <= c <= rect.end_col
        ]
        flt = evidence.filter_view(model.meta)
        if flt is not None:
            result["filter"] = flt
        if include_annotations:
            users = await user_directory()
            result["notes"] = [
                {"cell": cell_a1(n["row"], n["col"]), "content": n.get("content"),
                 "author": (evidence.person(users, n.get("user_id")) or {}).get("name") or n.get("user_id")}
                for n in notes
            ]
            root_ids = {c["id"] for c in roots}
            result["comment_threads"] = evidence.thread_summaries(
                [c for c in comments if c["id"] in root_ids or c.get("parent_comment_id") in root_ids], users,
            )
        if include_formatting:
            if not inline_formats:
                result["formats"] = _share_formats(described)
            if rules_unpainted:
                result["shown_note"] = (
                    "This sheet is too large to work out the colours its conditional-formatting rules "
                    "paint, so `shown` is missing; list_conditional_formatting_rules shows the rules."
                )
            elif not painted_complete:
                result["shown_note"] = (
                    "Some of the colours the grid draws in this sheet could not be worked out by this "
                    "server and are missing from `shown`."
                )
            result["row_heights"] = {
                str(r + 1): m.get("height") for r, m in sorted(model.row_meta.items())
                if m.get("height") is not None and (rect is None or rect.start_row <= r <= rect.end_row)
            }
            result["column_widths"] = {
                cell_a1(0, c)[:-1]: m.get("width") for c, m in sorted(model.col_meta.items())
                if m.get("width") is not None and (rect is None or rect.start_col <= c <= rect.end_col)
            }
            result["frozen_rows"] = model.sheet.get("frozen_rows", 0)
            result["frozen_cols"] = model.sheet.get("frozen_cols", 0)
        return result

    @mcp.tool(annotations=read_only("Find Cells"))
    async def find_cells(
        workbook_id: str,
        query: str,
        sheet_id: str | None = None,
        match_case: bool = False,
        match_entire_cell: bool = False,
        search_formulas: bool = False,
        search_notes_and_comments: bool = False,
    ) -> dict[str, Any]:
        """Search a workbook (or one sheet) for cells containing text, like Find (Ctrl+F).

        Every sheet of the workbook is searched unless `sheet_id` is given. Matches against
        each cell's value as text; with `search_formulas` the formula text is searched as
        well. As in Find, `?` in the query stands for any one character and `*` for any
        run of characters ('INV-1*', 'Q? total'), and case is ignored unless `match_case`.
        As Find does, it looks at every cell of a sheet, including cells in hidden
        rows. Returns up to 500 matches with sheet id, sheet name and address; `total` is
        how many there are and `truncated` says when more than 500 matched (narrow the
        query or search one sheet).

        Find looks at cells only. The text of cell notes and of comments is searched only
        when you ask for it with `search_notes_and_comments=true` (replies and resolved
        threads included); those matches come back as `note_matches` / `comment_matches`.
        """
        if not query:
            raise ExcelToolError("query: must not be empty.")
        wb = await fetch_workbook_full(workbook_id)
        targets = [s for s in wb["sheets"] if sheet_id is None or s["id"] == sheet_id]
        if sheet_id is not None and not targets:
            raise ExcelToolError(f"sheet_id: sheet '{sheet_id}' is not in workbook '{workbook_id}'.")
        hit = _matcher(query, match_case, match_entire_cell)
        matches: list[dict[str, Any]] = []
        await apply_build_rules()
        for sheet in targets:
            # block by block, so a sheet of a million cells is never held whole
            rows_total, _cols = await sheet_extent(sheet["id"])
            for top in builtins_range(0, max(rows_total, 1), FIND_WINDOW_ROWS):
                part = await fetch_cell_window(sheet["id"], top, top + FIND_WINDOW_ROWS - 1, 0, 16_383)
                found = [cell_from_response(row, part.get("formats")) for row in part["cells"]]
                _find_in(found, sheet, hit, search_formulas, matches)
        out: dict[str, Any] = {
            "query": query, "total": len(matches), "truncated": len(matches) > 500, "matches": matches[:500],
        }
        if search_notes_and_comments:
            users = await user_directory()
            names = {s["id"]: s["name"] for s in targets}
            out["note_matches"] = [
                evidence.note_view(n, users, names[s["id"]])
                for s in targets for n in await evidence.fetch_notes(s["id"]) if hit(n.get("content"))
            ]
            comments = await evidence.fetch_comments(workbook_id=workbook_id)
            out["comment_matches"] = [
                evidence.comment_view(c, users, names[c["sheet_id"]])
                for c in comments if c["sheet_id"] in names and hit(c.get("content"))
            ]
        return out

    @mcp.tool(annotations=destructive("Set Cell Value"))
    async def set_cell_value(
        sheet_id: str,
        cell: str,
        value: CellInput,
        allow_invalid: bool = False,
    ) -> dict[str, Any]:
        """Type a value into one cell and commit it (like typing in the cell and pressing Enter).

        The text is interpreted as the grid does: whole-string numbers become numbers,
        TRUE/FALSE become booleans, '34%' becomes 0.34 with the Percentage format,
        '1,234.5' becomes 1234.5 with the Comma format, a leading apostrophe forces text,
        and text starting with '=' is entered as a formula (see set_cell_formula). An empty
        value clears the content but keeps the formatting. Existing formatting is kept, and
        formulas on the same sheet that depend on the cell are recalculated.

        Dates: the app does not turn typed date text into a date, so '2026-08-18' or
        '8/18/2026' is stored as that text (formulas still read it as a date). For a real
        date value enter a formula such as '=DATE(2026,8,18)' (the app shows it as
        8/18/2026), or write the serial number and apply format_cells number_format
        'Short Date' / 'Long Date'; read_cells then returns the text the grid shows in
        `display`. The workspace's own "today" comes from check_backend_connection or
        '=TODAY()'.

        If the cell has a data-validation rule the value is checked first, exactly as the
        UI does: a rule with the 'blocking' error style rejects an invalid value; a
        'warning' rule rejects it unless `allow_invalid` is true (the dialog's "Yes").
        Protected sheets cannot be edited.
        """
        row, col = parse_cell(cell)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        info = await commit_input(model, row, col, input_text(value), allow_invalid=allow_invalid)
        summary = await model.flush_cells()
        return {"sheet_id": sheet_id, **info, **_recalc_note(summary)}

    @mcp.tool(annotations=destructive("Set Cell Formula"))
    async def set_cell_formula(
        sheet_id: str,
        cell: str,
        formula: str,
        computed_value: CellInput = None,
        allow_invalid: bool = False,
    ) -> dict[str, Any]:
        """Enter or replace a formula in one cell (e.g. '=SUM(A1:A10)', '=A1+B1', '=IF(A1>0,"Yes","No")').

        `formula` must start with '='. The formula text is stored and, as the UI does, its
        computed result is stored next to it as the cell value; dependent formulas on the
        sheet are recalculated. References to other sheets use 'Sheet Name'!A1.

        The server evaluates the common functions itself (SUM, AVERAGE, MIN, MAX, COUNT*,
        IF/IFS/IFERROR, AND/OR/NOT, ROUND*, VLOOKUP/HLOOKUP/XLOOKUP/INDEX/MATCH,
        SUMIF(S)/COUNTIF(S)/AVERAGEIF(S), HYPERLINK, text and date functions...). For a
        function it does not implement the call fails unless you pass `computed_value`,
        which is then stored as the cached result. Data-validation rules on the cell are
        enforced as in set_cell_value.

        As in the app, a formula's result is saved when its own sheet is written. A formula
        that refers to another sheet keeps the result it had when it was entered, so fill
        the sheets it refers to first (or enter the formula again afterwards); read_cells
        always shows the current result and flags a saved one that is out of date.
        """
        text: str = (formula or "").strip()
        if not text.startswith("=") or len(text) < 2:
            raise ExcelToolError("formula: must start with '=' followed by an expression, e.g. '=SUM(A1:A10)'.")
        row, col = parse_cell(cell)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        info = await commit_input(
            model, row, col, text, allow_invalid=allow_invalid, computed_value=computed_value,
        )
        summary = await model.flush_cells()
        return {"sheet_id": sheet_id, **info, **_recalc_note(summary)}

    @mcp.tool(annotations=destructive("Set Cell Values"))
    async def set_cell_values(
        sheet_id: str,
        start_cell: str,
        values: list[list[CellInput]],
        allow_invalid: bool = False,
        computed_values: list[ComputedResult] | None = None,
    ) -> dict[str, Any]:
        """Write a whole range in one call, starting at `start_cell` (its top-left corner).

        `values` is a list of rows, each a list of cell inputs (text, number, boolean or
        null). Every entry is interpreted exactly like set_cell_value - including formulas
        starting with '=' (they may refer to other cells of the same block or to other
        sheets) and data-validation checks - and null/empty entries clear that cell's
        content. This is the way to fill a sheet: send a sheet's header and all its rows
        together instead of one cell at a time. Works on any sheet of the workbook.

        Formulas are stored with their result, which the server works out itself for the
        common functions (see set_cell_formula; HYPERLINK included). If a formula of the
        block uses a function it cannot work out, nothing is written and the error names
        the cells: send the block again with those results in `computed_values`, e.g.
        [{"cell": "E5", "value": 12.5}]. A formula's result is saved when its own sheet is
        written, so fill the sheets a formula refers to before the sheet that holds it.

        At most 5000 cells per call. Storing is not instant: on a backend that commits cell by
        cell (about 60-70 cells per second) a 500-cell block takes under 10 seconds and 5000
        cells more than a minute; split larger data into several calls by rows.
        """
        if not values or not any(values):
            raise ExcelToolError("values: provide at least one row with at least one value.")
        total: int = sum(len(r) for r in values)
        if total > MAX_WRITE_CELLS:
            raise ExcelToolError(f"values: too many cells ({total}); the limit is {MAX_WRITE_CELLS} per call.")
        row0, col0 = parse_cell(start_cell, "start_cell")
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        formulas: list[tuple[int, int, str]] = []
        warnings: list[str] = []
        for r_off, row_values in enumerate(values):
            for c_off, raw in enumerate(row_values):
                text: str = input_text(raw)
                if text.strip().startswith("="):
                    formulas.append((row0 + r_off, col0 + c_off, text))
                    continue
                info = await commit_input(model, row0 + r_off, col0 + c_off, text, allow_invalid=allow_invalid)
                if info.get("validation_warning"):
                    warnings.append(f"{info['cell']}: {info['validation_warning']}")
        given: dict[tuple[int, int], Any] = {}
        positions = {(row, col) for row, col, _text in formulas}
        for item in computed_values or []:
            key = parse_cell(item.cell, "computed_values.cell")
            if key not in positions:
                raise ExcelToolError(
                    f"computed_values: {cell_a1(*key)} is not a formula cell of this block "
                    f"(formula cells here: {', '.join(cell_a1(r, c) for r, c, _t in formulas[:20]) or 'none'})."
                )
            if item.value is None:
                raise ExcelToolError(f"computed_values: give the result of {cell_a1(*key)} as `value`.")
            given[key] = item.value
        unresolved: list[NeedsComputedValue] = []
        for row, col, text in formulas:
            try:
                info = await commit_input(
                    model, row, col, text, allow_invalid=allow_invalid, computed_value=given.get((row, col)),
                )
            except NeedsComputedValue as exc:
                unresolved.append(exc)
                continue
            if info.get("validation_warning"):
                warnings.append(f"{info['cell']}: {info['validation_warning']}")
        if unresolved:
            listed: str = "; ".join(f"{e.cell} ({e.reason})" for e in unresolved[:25])
            more: str = f" and {len(unresolved) - 25} more" if len(unresolved) > 25 else ""
            example: str = json.dumps([{"cell": unresolved[0].cell, "value": "<its result>"}])
            raise ExcelToolError(
                f"values: nothing was written. {len(unresolved)} formula(s) of this block cannot be given a "
                f"computed result by this server: {listed}{more}. Send the block again with their results "
                f"in computed_values, e.g. computed_values={example} (the app recalculates formulas when "
                "the workbook is opened), or write those cells one by one with set_cell_formula and its "
                "computed_value."
            )
        width: int = max(len(r) for r in values)
        rect = Rect(row0, row0 + len(values) - 1, col0, col0 + width - 1)
        summary = await model.flush_cells()
        out: dict[str, Any] = {
            "sheet_id": sheet_id, "range": rect.a1(), "cells_written": total, **_recalc_note(summary),
        }
        if warnings:
            out["validation_warnings"] = warnings
        return out

    @mcp.tool(annotations=destructive("Clear Cells"))
    async def clear_cells(
        sheet_id: str,
        range: str,
        mode: Literal["contents", "formats", "all"] = "contents",
    ) -> dict[str, Any]:
        """Clear a range (Home > Clear, or the Delete key for contents).

        `mode`: 'contents' removes values and formulas but keeps formatting and validation
        rules (Clear Contents / Delete key); 'formats' removes formatting but keeps values
        (Clear Formats); 'all' removes the cells entirely (Clear All). Dependent formulas on
        the sheet are recalculated. Protected sheets cannot be edited.
        """
        rect = parse_range(range)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        affected: int = 0
        for key in [k for k in sorted(model.cells) if rect.contains(*k)]:
            target = model.cells[key]
            affected += 1
            if mode == "contents":
                target.v, target.f, target.display = None, None, None
                target.fmt.pop("is_checkbox", None)
            elif mode == "formats":
                merge = target.fmt.get("merge_info")
                target.fmt = {"merge_info": merge} if merge else {}
            else:
                target.v, target.f, target.display = None, None, None
                target.fmt, target.dv, target.hl = {}, None, None
            model.dirty.add(key)
        summary = await model.flush_cells()
        return {"sheet_id": sheet_id, "range": rect.a1(), "mode": mode, "cells_affected": affected,
                **_recalc_note(summary)}


def _recalc_note(summary: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if summary.get("recalculated"):
        out["recalculated"] = summary["recalculated"]
    if summary.get("not_recalculated"):
        out["not_recalculated"] = summary["not_recalculated"]
        out["note"] = (
            "Some dependent formulas use functions this server cannot evaluate; their cached "
            "values were left unchanged and will refresh when the workbook is opened in the app."
        )
    return out
