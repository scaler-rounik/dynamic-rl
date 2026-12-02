"""In-memory view of one sheet: cells, row/column metadata and the metadata JSON.

A tool loads a :class:`SheetModel`, edits it the way the browser's workbook store would,
then calls :meth:`SheetModel.flush_cells` / :meth:`SheetModel.save_metadata`, which send
the same requests the UI's backend-sync layer sends (``POST /api/cells/batch``,
``PATCH /api/sheets/{id}``, ``PATCH /api/sheets/{id}/rows|cols/{n}``).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from excel_mcp import cellcodec
from excel_mcp.a1 import Rect, cell_a1, try_parse_range
from excel_mcp.cellcodec import (
    Cell,
    cell_from_response,
    cell_to_operation,
    js_number_str,
    ordered_format,
)
from excel_mcp.client import backend, sheet_ref, workbook_ref
from excel_mcp.errors import BackendError, ExcelToolError
from excel_mcp.formula import (
    EvalContext,
    FormulaError,
    FormulaSyntaxError,
    RangeValue,
    UnsupportedFormula,
    evaluate,
    extract_references,
    parse_formula,
)
from excel_mcp.formula import engine as formula_engine
from excel_mcp.identity import newer_ui
from excel_mcp.sheetreads import (  # noqa: F401 - re-exported for the tools
    LARGE_SHEET_CELLS,
    VIEWPORT_WINDOW_ROWS,
    fetch_cell_window,
    fetch_sheet_cells,
    sheet_extent,
)

VIEWPORT_MAX_ROW: int = 1_048_575
VIEWPORT_MAX_COL: int = 16_383
BATCH_CHUNK: int = 500
DEFAULT_ROW_HEIGHT: int = 20     # DEFAULT_GRID_CONFIG.defaultRowHeight
DEFAULT_COL_WIDTH: int = 64      # DEFAULT_GRID_CONFIG.defaultColumnWidth
INITIAL_ROWS: int = 10000
INITIAL_COLS: int = 10000

# Key order of sheetDataToMetadataJson.
_META_ORDER: tuple[str, ...] = (
    "tables", "charts", "pivotTables", "images", "slicers", "timelines", "shapes",
    "isFilterEnabled", "filterState", "sortState", "sheetViews", "activeSheetViewId",
    "defaultFilterState", "defaultSortState", "columnConfigs", "rowConfigs", "tabColor",
    "horizontalPageBreaks", "verticalPageBreaks", "isRTL",
)
_META_LISTS: frozenset[str] = frozenset({
    "tables", "charts", "pivotTables", "images", "slicers", "timelines", "shapes",
    "sheetViews", "horizontalPageBreaks", "verticalPageBreaks",
})


async def fetch_sheet(sheet_id: str) -> dict[str, Any]:
    """``GET /api/sheets/{id}`` with a friendlier not-found message."""
    try:
        return await backend.get(f"/sheets/{sheet_ref(sheet_id)}")
    except BackendError as exc:
        if exc.status == 404:
            raise ExcelToolError(
                f"sheet_id: no sheet with id '{sheet_id}' (it may be deleted). "
                "Use list_sheets to find sheet ids."
            ) from exc
        raise


async def fetch_workbook_full(workbook_id: str) -> dict[str, Any]:
    """``GET /api/workbooks/{id}/full`` (workbook + its non-deleted sheets)."""
    try:
        data: dict[str, Any] = await backend.get(f"/workbooks/{workbook_ref(workbook_id)}/full")
    except BackendError as exc:
        if exc.status == 404:
            raise ExcelToolError(
                f"workbook_id: no workbook with id '{workbook_id}'. Use list_workbooks to find ids."
            ) from exc
        raise
    data["sheets"] = sorted(data.get("sheets") or [], key=lambda s: s["sheet_index"])
    return data


async def apply_build_rules() -> None:
    """Use the save and parse rules of the UI build the backend belongs to (``identity.newer_ui``)."""
    newer: bool = await newer_ui()
    cellcodec.DATE_TEXT_TYPED = newer
    formula_engine.NEWER_PARSER = newer


async def backend_now() -> datetime:
    """The backend's clock (the app can run with a frozen date), read from ``GET /api/health``."""
    try:
        health = await backend.get("/health")
        stamp: str = str(health.get("timestamp", "")).replace("Z", "")
        return datetime.fromisoformat(stamp)
    except (ExcelToolError, ValueError):
        return datetime.utcnow()


def parse_metadata(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def serialize_metadata(meta: dict[str, Any]) -> str:
    """Serialise like ``sheetDataToMetadataJson``: fixed key order, empty lists dropped."""
    out: dict[str, Any] = {}
    for key in _META_ORDER:
        if key not in meta:
            continue
        value: Any = meta[key]
        if key in _META_LISTS and not value:
            continue
        if key in ("isFilterEnabled", "isRTL", "tabColor", "filterState", "sortState",
                   "activeSheetViewId", "defaultFilterState", "defaultSortState") and not value:
            continue
        if key in ("columnConfigs", "rowConfigs") and not value:
            continue
        if key == "pivotTables":
            value = [_with_aggregation(pt) for pt in value]
        out[key] = value
    for key, value in meta.items():
        if key not in out and key not in _META_ORDER:
            out[key] = value
    return json.dumps(out, separators=(",", ":"), ensure_ascii=False)


def _with_aggregation(pivot: dict[str, Any]) -> dict[str, Any]:
    config: dict[str, Any] = dict(pivot.get("config") or {})
    if isinstance(config.get("values"), list):
        config["values"] = [
            {**fld, "aggregation": str(fld.get("sumtype") or "SUM").lower()} for fld in config["values"]
        ]
    return {**pivot, "config": config}


class SheetModel:
    """Cells + metadata of one sheet, loaded once per tool call."""

    def __init__(self, sheet: dict[str, Any], viewport: dict[str, Any]) -> None:
        self.sheet: dict[str, Any] = sheet
        self.id: str = sheet["id"]
        self.name: str = sheet["name"]
        self.workbook_id: str = sheet["workbook_id"]
        formats: dict[str, dict[str, Any]] | None = viewport.get("formats")
        self.cells: dict[tuple[int, int], Cell] = {}
        for row in viewport.get("cells") or []:
            cell = cell_from_response(row, formats)
            self.cells[(cell.row, cell.col)] = cell
        self.row_meta: dict[int, dict[str, Any]] = {
            int(k): v for k, v in (viewport.get("row_metadata") or {}).items()
        }
        self.col_meta: dict[int, dict[str, Any]] = {
            int(k): v for k, v in (viewport.get("col_metadata") or {}).items()
        }
        self.meta: dict[str, Any] = parse_metadata(sheet.get("metadata_json"))
        self.dirty: set[tuple[int, int]] = set()
        self._changed_rows: dict[int, dict[str, Any]] = {}
        self._changed_cols: dict[int, dict[str, Any]] = {}
        self._peers: dict[str, SheetModel | None] = {}
        self._workbook: dict[str, Any] | None = None
        self._now: datetime | None = None
        self.not_recalculated: list[str] = []

    # ------------------------------------------------------------------ loading

    @classmethod
    async def load(cls, sheet_id: str, sheet: dict[str, Any] | None = None) -> "SheetModel":
        await apply_build_rules()
        info: dict[str, Any] = sheet or await fetch_sheet(sheet_id)
        viewport: dict[str, Any] = await fetch_sheet_cells(sheet_id, include_formats=True)
        return cls(info, viewport)

    def ensure_editable(self) -> None:
        """The UI refuses edits on a protected sheet (``ensureSheetEditable``)."""
        if self.sheet.get("is_protected"):
            raise ExcelToolError(
                f"Sheet '{self.name}' is protected, so it cannot be edited. "
                "Unprotect it in the app first."
            )

    async def workbook(self) -> dict[str, Any]:
        if self._workbook is None:
            self._workbook = await fetch_workbook_full(self.workbook_id)
        return self._workbook

    # -------------------------------------------------------------------- cells

    def get(self, row: int, col: int) -> Cell | None:
        return self.cells.get((row, col))

    def ensure(self, row: int, col: int) -> Cell:
        cell = self.cells.get((row, col))
        if cell is None:
            cell = Cell(row=row, col=col)
            self.cells[(row, col)] = cell
        return cell

    def touch(self, row: int, col: int) -> Cell:
        """Get-or-create the cell and mark it to be written back."""
        cell = self.ensure(row, col)
        self.dirty.add((row, col))
        return cell

    def value(self, row: int, col: int) -> Any:
        cell = self.cells.get((row, col))
        return None if cell is None else cell.v

    def is_empty(self, row: int, col: int) -> bool:
        cell = self.cells.get((row, col))
        return cell is None or cell.v is None or cell.v == ""

    def extent(self) -> tuple[int, int]:
        """``(max_row, max_col)`` of stored cells (``(-1, -1)`` for an empty sheet)."""
        if not self.cells:
            return (-1, -1)
        return (max(r for r, _ in self.cells), max(c for _, c in self.cells))

    def used_range(self) -> Rect | None:
        keys = [k for k, c in self.cells.items() if not c.is_blank()]
        if not keys:
            return None
        return Rect(min(r for r, _ in keys), max(r for r, _ in keys),
                    min(c for _, c in keys), max(c for _, c in keys))

    def expand_region(self, row: int, col: int) -> Rect:
        """Contiguous data block around a cell (the grid's ``expandToDataRegion``)."""
        rect = Rect(row, row, col, col)
        changed: bool = True
        while changed:
            changed = False
            r1, r2, c1, c2 = rect.start_row, rect.end_row, rect.start_col, rect.end_col
            if r1 > 0 and any(not self.is_empty(r1 - 1, c) for c in range(max(0, c1 - 1), c2 + 2)):
                r1, changed = r1 - 1, True
            if any(not self.is_empty(r2 + 1, c) for c in range(max(0, c1 - 1), c2 + 2)):
                r2, changed = r2 + 1, True
            if c1 > 0 and any(not self.is_empty(r, c1 - 1) for r in range(max(0, r1 - 1), r2 + 2)):
                c1, changed = c1 - 1, True
            if any(not self.is_empty(r, c2 + 1) for r in range(max(0, r1 - 1), r2 + 2)):
                c2, changed = c2 + 1, True
            rect = Rect(r1, r2, c1, c2)
        return rect

    def remap_cells(self, remap: Callable[[int, int], tuple[int, int]]) -> None:
        """Move every cell to ``remap(row, col)`` the way the store rewrites ``cellData`` keys.

        The backend stores one row per position, so a move is saved positionally: each
        target position is written with the moved content (keeping the id / stored hashes
        of whatever row already sits there) and each vacated position is deleted.
        """
        old: dict[tuple[int, int], Cell] = self.cells
        new: dict[tuple[int, int], Cell] = {}
        for (row, col), cell in old.items():
            target: tuple[int, int] = remap(row, col)
            occupant = old.get(target)
            new[target] = Cell(
                row=target[0], col=target[1], v=cell.v, f=cell.f, fmt=dict(cell.fmt), dv=cell.dv,
                hl=cell.hl, display=cell.display, stored_type=cell.stored_type,
                id=occupant.id if occupant else None,
                stored_format_hash=occupant.stored_format_hash if occupant else None,
                stored_dv=occupant.stored_dv if occupant else None,
            )
        for key, cell in old.items():
            moved = new.get(key)
            if moved is None or _content(moved) != _content(cell):
                self.dirty.add(key)
        for key in new:
            if key not in old:
                self.dirty.add(key)
        self.cells = new

    # ----------------------------------------------------------------- formulas

    async def _peer(self, sheet_name: str) -> "SheetModel | None":
        key: str = sheet_name.lower()
        if key == self.name.lower():
            return self
        if key not in self._peers:
            workbook = await self.workbook()
            match = next((s for s in workbook["sheets"] if s["name"].lower() == key), None)
            self._peers[key] = await SheetModel.load(match["id"], match) if match else None
        return self._peers[key]

    async def _prepare_context(self, asts: list[tuple[Any, ...]], **overrides: Any) -> EvalContext:
        """Preload referenced sheets and the clock so evaluation itself is synchronous."""
        for ast in asts:
            for ref_sheet, *_rest in extract_references(ast):
                if ref_sheet is not None:
                    await self._peer(ref_sheet)
        if self._now is None:
            # TODAY()/NOW(), and the year the app assumes for date text such as "3/14"
            self._now = await backend_now()
        year: int = self._now.year

        def get_cell(sheet: str | None, row: int, col: int) -> Any:
            model: SheetModel | None = self if sheet is None else self._peers.get(sheet.lower(), None)
            if sheet is not None and sheet.lower() == self.name.lower():
                model = self
            if model is None:
                return FormulaError("#REF!")
            cell = model.cells.get((row, col))
            return None if cell is None else cell.operand_value(year)

        def get_extent(sheet: str | None) -> tuple[int, int]:
            model: SheetModel | None = self if sheet is None else self._peers.get(sheet.lower(), self)
            return (model or self).extent()

        def sheet_exists(name: str) -> bool:
            return name.lower() == self.name.lower() or self._peers.get(name.lower()) is not None

        now_value: datetime = self._now
        return EvalContext(
            get_cell=overrides.pop("get_cell", get_cell), get_extent=get_extent,
            now=lambda: now_value, sheet_exists=sheet_exists, **overrides,
        )

    async def evaluate_formula(self, formula: str, row: int, col: int) -> Any:
        """Evaluate formula text as if it sat in ``(row, col)`` of this sheet.

        Raises :class:`FormulaSyntaxError` or :class:`UnsupportedFormula`.
        """
        ast = parse_formula(formula)
        ctx = await self._prepare_context([ast], current=(row, col))
        result: Any = evaluate(ast, ctx)
        if isinstance(result, RangeValue):
            result = result.rows[0][0] if result.rows and result.rows[0] else None
        return result

    async def recalculate(self, changed: set[tuple[int, int]]) -> list[tuple[int, int]]:
        """Recompute this sheet's formulas that depend (transitively) on ``changed``.

        Like the store's ``recalculateFormulas``, only the active sheet is recalculated.
        A dependent whose formula this server cannot evaluate keeps its cached value and
        is listed in ``not_recalculated``.
        """
        parsed: dict[tuple[int, int], tuple[Any, ...]] = {}
        deps: dict[tuple[int, int], list[tuple[int, int, int, int]]] = {}
        own: str = self.name.lower()
        for key, cell in self.cells.items():
            if not cell.f or not cell.f.startswith("="):
                continue
            try:
                ast = parse_formula(cell.f)
            except FormulaSyntaxError:
                continue
            parsed[key] = ast
            deps[key] = [
                (r1, c1, r2, c2) for sheet, r1, c1, r2, c2 in extract_references(ast)
                if sheet is None or sheet.lower() == own
            ]
        affected: set[tuple[int, int]] = set()
        frontier: set[tuple[int, int]] = set(changed)
        while frontier:
            nxt: set[tuple[int, int]] = set()
            for key, rects in deps.items():
                if key in affected or key in changed:
                    continue
                if any(r1 <= fr <= r2 and c1 <= fc <= c2 for (fr, fc) in frontier for (r1, c1, r2, c2) in rects):
                    affected.add(key)
                    nxt.add(key)
            frontier = nxt
        if not affected:
            return []
        ctx = await self._prepare_context([parsed[k] for k in affected])
        done: set[tuple[int, int]] = set()
        updated: list[tuple[int, int]] = []

        def compute(key: tuple[int, int], stack: tuple[tuple[int, int], ...]) -> None:
            if key in done or key in stack:
                return
            for (r1, c1, r2, c2) in deps[key]:
                for other in affected:
                    if other != key and r1 <= other[0] <= r2 and c1 <= other[1] <= c2:
                        compute(other, stack + (key,))
            done.add(key)
            cell = self.cells[key]
            ctx.current = key
            try:
                result = evaluate(parsed[key], ctx)
            except UnsupportedFormula:
                self.not_recalculated.append(cell_a1(*key))
                return
            except (FormulaSyntaxError, RecursionError):
                return
            if isinstance(result, RangeValue):
                result = result.rows[0][0] if result.rows and result.rows[0] else None
            new_value: Any = stored_formula_value(result)
            if not _same_value(cell.calc_value(), new_value):
                cell.v = new_value
                cell.display = None
                self.apply_result_format(cell)
                updated.append(key)

        for key in sorted(affected):
            compute(key, ())
        return updated

    def apply_result_format(self, cell: Cell) -> None:
        """Give a numeric formula result the Date format the app infers for it, if any.

        Mirrors ``applyFormulaResult``: only when the cell has no explicit number format,
        and the formula starts with TODAY/DATE/DATEVALUE (or is a bare NOW()/TIME() call),
        or references a date-formatted cell on this sheet.
        """
        if not cell.f or isinstance(cell.v, bool) or not isinstance(cell.v, (int, float)):
            return
        from excel_mcp.dates import infer_result_format

        def lookup(row: int, col: int) -> dict[str, Any] | None:
            other = self.cells.get((row, col))
            return other.fmt if other is not None else None

        changes = infer_result_format(cell.f, cell.fmt, lookup)
        for key, value in (changes or {}).items():
            if value is None:
                cell.fmt.pop(key, None)
            else:
                cell.fmt[key] = value

    async def live_formula_values(self) -> dict[tuple[int, int], Any]:
        """Freshly calculated value of every formula cell on this sheet (read-only).

        The app saves a formula's result next to the formula, but only re-saves the
        formulas of the sheet being edited: a formula that depends on *another* sheet keeps
        its old stored result until that sheet is edited too, while the app itself shows
        the recalculated number as soon as the workbook is opened. This computes what the
        app would show - referenced formula cells, on this or any other sheet, are
        evaluated on demand instead of trusting their stored results. Cells whose formula
        this server cannot evaluate are left out (callers keep the stored value).
        """
        own: str = self.name.lower()
        models: dict[str, SheetModel | None] = {own: self}
        parsed: dict[tuple[str, int, int], tuple[Any, ...]] = {}
        pending: list[tuple[str, SheetModel]] = [(own, self)]
        while pending:
            sheet_key, model = pending.pop()
            for (row, col), cell in model.cells.items():
                if not cell.f or not cell.f.startswith("="):
                    continue
                try:
                    ast = parse_formula(cell.f)
                except FormulaSyntaxError:
                    continue
                parsed[(sheet_key, row, col)] = ast
                for ref_sheet, *_rest in extract_references(ast):
                    ref_key: str | None = ref_sheet.lower() if ref_sheet is not None else None
                    if ref_key is not None and ref_key not in models:
                        peer = await self._peer(ref_sheet)
                        models[ref_key] = peer
                        if peer is not None:
                            pending.append((ref_key, peer))
        if not any(key[0] == own for key in parsed):
            return {}
        if self._now is None:
            self._now = await backend_now()
        now_value: datetime = self._now
        year: int = now_value.year
        memo: dict[tuple[str, int, int], Any] = {}          # value other formulas read
        held: dict[tuple[str, int, int], Any] = {}          # value the cell itself holds, when different
        failed: set[tuple[str, int, int]] = set()
        active: set[tuple[str, int, int]] = set()

        def value_of(sheet_key: str, row: int, col: int) -> Any:
            model = models.get(sheet_key)
            if model is None:
                return FormulaError("#REF!")
            cell = model.cells.get((row, col))
            if cell is None:
                return None
            key = (sheet_key, row, col)
            ast = parsed.get(key)
            if ast is None or key in failed or key in active:      # plain value, or keep the stored result
                return cell.operand_value(year)
            if key in memo:
                return memo[key]
            active.add(key)
            try:
                ctx = EvalContext(
                    get_cell=lambda sh, r, c: value_of(sh.lower() if sh is not None else sheet_key, r, c),
                    get_extent=lambda sh: (models.get(sh.lower() if sh is not None else sheet_key) or model).extent(),
                    now=lambda: now_value,
                    sheet_exists=lambda name: models.get(name.lower()) is not None,
                    current=(row, col),
                )
                result: Any = evaluate(ast, ctx)
            except (UnsupportedFormula, FormulaSyntaxError, RecursionError):
                failed.add(key)
                return cell.operand_value(year)
            finally:
                active.discard(key)
            if isinstance(result, RangeValue):
                result = result.rows[0][0] if result.rows and result.rows[0] else None
            if isinstance(result, float) and result == int(result) and abs(result) < 1e15:
                result = float(int(result))
            if isinstance(result, str) and cell.fmt.get("number_format") != "Text":
                from excel_mcp.dates import date_text_serial

                serial = date_text_serial(result, year)
                if serial is not None:
                    held[key] = result
                    result = serial
            memo[key] = result
            return result

        from excel_mcp.dates import date_text_serial

        live: dict[tuple[int, int], Any] = {}
        for key in sorted(k for k in parsed if k[0] == own):
            value_of(*key)
            if key in failed:
                continue
            own_value: Any = held.get(key, memo.get(key))
            own_value = own_value.code if isinstance(own_value, FormulaError) else own_value
            stored: Any = self.cells[(key[1], key[2])].v
            if (isinstance(stored, str) and isinstance(own_value, (int, float)) and not isinstance(own_value, bool)
                    and date_text_serial(stored, year) == float(own_value)):
                # the stored result is the same date written as text (e.g. ='WA'!B36 -> "2026-08-25"):
                # keep the readable form rather than report the serial number as a change
                own_value = stored
            live[(key[1], key[2])] = own_value
        return live

    # ------------------------------------------------------------------ writing

    async def flush_cells(self, recalc: bool = True) -> dict[str, Any]:
        """Send every dirty cell through ``POST /api/cells/batch`` (plus format/dv resets)."""
        if not self.dirty:
            return {"updated": 0, "deleted": 0, "recalculated": []}
        await apply_build_rules()
        recalculated: list[tuple[int, int]] = []
        if recalc:
            recalculated = await self.recalculate(set(self.dirty))
            self.dirty.update(recalculated)
        operations: list[dict[str, Any]] = []
        resets: list[tuple[int, dict[str, Any]]] = []
        for key in sorted(self.dirty):
            cell = self.cells.get(key)
            if cell is None:
                operations.append({"op": "delete", "row": key[0], "col": key[1]})
                continue
            op = cell_to_operation(cell)
            if op["op"] == "delete":
                if cell.id is not None:
                    operations.append(op)
                self.cells.pop(key, None)
                continue
            operations.append(op)
            if cell.id is not None:
                reset: dict[str, Any] = {}
                if cell.stored_format_hash and not ordered_format(cell):
                    reset["format_hash"] = None
                if cell.stored_dv and not cell.dv:
                    reset["dv"] = None
                if reset:
                    resets.append((cell.id, reset))
        totals: dict[str, Any] = {"updated": 0, "deleted": 0}
        errors: list[Any] = []
        for start in range(0, len(operations), BATCH_CHUNK):
            result = await backend.post(
                "/cells/batch",
                json={"sheet_id": self.id, "operations": operations[start:start + BATCH_CHUNK]},
            )
            totals["updated"] += result.get("updated", 0)
            totals["deleted"] += result.get("deleted", 0)
            errors.extend(result.get("errors") or [])
        if errors:
            raise ExcelToolError(f"The backend rejected some cell writes: {errors[:5]}")
        for cell_id, reset in resets:
            await backend.patch(f"/cells/{cell_id}", json=reset)
        self.dirty.clear()
        totals["recalculated"] = [cell_a1(r, c) for r, c in recalculated]
        if self.not_recalculated:
            totals["not_recalculated"] = sorted(set(self.not_recalculated))
        return totals

    # ----------------------------------------------------------------- metadata

    def row_config(self, row: int) -> dict[str, Any]:
        configs: dict[str, Any] = self.meta.get("rowConfigs") or {}
        cfg: dict[str, Any] = dict(configs.get(str(row)) or {})
        stored = self.row_meta.get(row)
        if stored and stored.get("height") is not None:
            cfg["height"] = stored["height"]
        return cfg

    def col_config(self, col: int) -> dict[str, Any]:
        configs: dict[str, Any] = self.meta.get("columnConfigs") or {}
        cfg: dict[str, Any] = dict(configs.get(str(col)) or {})
        stored = self.col_meta.get(col)
        if stored and stored.get("width") is not None:
            cfg["width"] = stored["width"]
        return cfg

    def row_height(self, row: int) -> int:
        cfg = self.row_config(row)
        return 0 if cfg.get("hidden") else int(cfg.get("height") or DEFAULT_ROW_HEIGHT)

    def col_width(self, col: int) -> int:
        cfg = self.col_config(col)
        return 0 if cfg.get("hidden") else int(cfg.get("width") or DEFAULT_COL_WIDTH)

    def set_row_config(self, row: int, **updates: Any) -> None:
        configs: dict[str, Any] = dict(self.meta.get("rowConfigs") or {})
        cfg: dict[str, Any] = {**self.row_config(row), **updates}
        configs[str(row)] = cfg
        self.meta["rowConfigs"] = configs
        self._changed_rows[row] = cfg

    def set_col_config(self, col: int, **updates: Any) -> None:
        configs: dict[str, Any] = dict(self.meta.get("columnConfigs") or {})
        cfg: dict[str, Any] = {**self.col_config(col), **updates}
        configs[str(col)] = cfg
        self.meta["columnConfigs"] = configs
        self._changed_cols[col] = cfg

    def items(self, kind: str) -> list[dict[str, Any]]:
        """Mutable list of ``tables`` / ``charts`` / ``pivotTables`` / ``slicers`` / ``shapes``."""
        value = self.meta.get(kind)
        if not isinstance(value, list):
            value = []
            self.meta[kind] = value
        return value

    async def save_metadata(self, extra: dict[str, Any] | None = None) -> None:
        """``PATCH /api/sheets/{id}`` with ``metadata_json``, then sync changed sizes.

        Mirrors ``saveSheetMetadataToBackend``: the merged row/column configs are stored
        in the JSON, and widths/heights are mirrored into ``col_metadata``/``row_metadata``.
        """
        merged_rows: dict[str, Any] = dict(self.meta.get("rowConfigs") or {})
        for row, stored in self.row_meta.items():
            if stored.get("height") is not None and str(row) not in merged_rows:
                merged_rows[str(row)] = {"height": stored["height"]}
        merged_cols: dict[str, Any] = dict(self.meta.get("columnConfigs") or {})
        for col, stored in self.col_meta.items():
            if stored.get("width") is not None and str(col) not in merged_cols:
                merged_cols[str(col)] = {"width": stored["width"]}
        if merged_rows:
            self.meta["rowConfigs"] = dict(sorted(merged_rows.items(), key=lambda kv: int(kv[0])))
        if merged_cols:
            self.meta["columnConfigs"] = dict(sorted(merged_cols.items(), key=lambda kv: int(kv[0])))
        payload: dict[str, Any] = {"metadata_json": serialize_metadata(self.meta)}
        if extra:
            payload.update(extra)
        self.sheet = await backend.patch(f"/sheets/{self.id}", json=payload)
        for col, cfg in sorted(self._changed_cols.items()):
            body: dict[str, Any] = {}
            if cfg.get("width") is not None:
                body["width"] = int(cfg["width"])
            if "hidden" in cfg:
                body["is_hidden"] = bool(cfg["hidden"])
            if body:
                self.col_meta[col] = await backend.patch(f"/sheets/{self.id}/cols/{col}", json=body)
        for row, cfg in sorted(self._changed_rows.items()):
            body = {}
            if cfg.get("height") is not None:
                body["height"] = int(cfg["height"])
            if "hidden" in cfg:
                body["is_hidden"] = bool(cfg["hidden"])
            if body:
                self.row_meta[row] = await backend.patch(f"/sheets/{self.id}/rows/{row}", json=body)
        self._changed_cols.clear()
        self._changed_rows.clear()

    # ------------------------------------------------------------------ lookups

    def find_table(self, name: str) -> dict[str, Any]:
        tables: list[dict[str, Any]] = self.meta.get("tables") or []
        for table in tables:
            if str(table.get("name", "")).lower() == name.strip().lower():
                return table
        known: str = ", ".join(str(t.get("name")) for t in tables) or "none"
        raise ExcelToolError(
            f"table_name: no table named '{name}' on sheet '{self.name}' (tables here: {known})."
        )

    def table_rect(self, table: dict[str, Any]) -> Rect:
        rect = try_parse_range(table.get("range"))
        if rect is None:
            raise ExcelToolError(f"Table '{table.get('name')}' has an unreadable range '{table.get('range')}'.")
        return rect

    def find_item(self, kind: str, item_id: str, arg: str, label: str) -> dict[str, Any]:
        entries: list[dict[str, Any]] = self.meta.get(kind) or []
        for entry in entries:
            if entry.get("id") == item_id:
                return entry
        known: str = ", ".join(str(e.get("id")) for e in entries) or "none"
        raise ExcelToolError(
            f"{arg}: no {label} with id '{item_id}' on sheet '{self.name}' ({label} ids here: {known})."
        )

    def find_pivot(self, name: str) -> dict[str, Any]:
        pivots: list[dict[str, Any]] = self.meta.get("pivotTables") or []
        for pivot in pivots:
            if str(pivot.get("name", "")).lower() == name.strip().lower():
                return pivot
        known: str = ", ".join(str(p.get("name")) for p in pivots) or "none"
        raise ExcelToolError(
            f"pivot_table_name: no PivotTable named '{name}' on sheet '{self.name}' "
            f"(PivotTables here: {known})."
        )


def _content(cell: Cell) -> tuple[Any, ...]:
    return (cell.v, cell.f, json.dumps(cell.fmt, sort_keys=True, default=str), json.dumps(cell.dv, sort_keys=True), cell.hl)


def _uses_clock(node: Any) -> bool:
    if not isinstance(node, tuple) or not node:
        return False
    if node[0] == "func":
        return node[1] in ("TODAY", "NOW") or any(_uses_clock(arg) for arg in node[2])
    if node[0] == "array":
        return any(_uses_clock(item) for row in node[1] for item in row)
    return any(_uses_clock(child) for child in node[1:])


def stored_formula_value(result: Any) -> Any:
    """``scalarToStoredCellValue``: errors are stored as their code text."""
    if isinstance(result, FormulaError):
        return result.code
    if isinstance(result, float) and result == int(result) and abs(result) < 1e15:
        return float(int(result))
    return result


def _same_value(old: Any, new: Any) -> bool:
    if isinstance(old, FormulaError):
        old = old.code
    if isinstance(old, bool) or isinstance(new, bool):
        return old is new
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return js_number_str(old) == js_number_str(new)
    return old == new
