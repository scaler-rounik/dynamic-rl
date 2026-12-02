"""Table styles and the cell formatting a table style produces.

``apply_table_style`` is a port of the grid's ``handleApplyTableStyle``
(``components/spreadsheet/SpreadsheetGrid/useTableOperations.ts``); the style catalogue
in ``data/table_styles.json`` is extracted from the Table Design ribbon sources.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from excel_mcp.a1 import Rect
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel

DATA_DIR: Path = Path(__file__).resolve().parent / "data"
BORDER_THIN: int = 1
BORDER_MEDIUM: int = 8

DEFAULT_TABLE_STYLE_OPTIONS: dict[str, bool] = {
    "headerRow": True, "totalRow": False, "bandedRows": True, "firstColumn": False,
    "lastColumn": False, "bandedColumns": False, "filterButton": True,
}
OPTION_KEYS: tuple[str, ...] = tuple(DEFAULT_TABLE_STYLE_OPTIONS)


@lru_cache(maxsize=None)
def load_styles(kind: str) -> dict[str, list[dict[str, str]]]:
    """``kind`` is ``table``, ``pivot`` or ``slicer``."""
    return json.loads((DATA_DIR / f"{kind}_styles.json").read_text())


def tooltip_to_style_id(tooltip: str) -> str:
    """``"Orange, Table Style Medium 3"`` -> ``"TableStyleMedium3"`` (frontend helper)."""
    if not tooltip or tooltip == "None":
        return "TableStyleNone"
    match = re.search(r"Table Style (Light|Medium|Dark) (\d+)$", tooltip)
    return f"TableStyle{match.group(1)}{match.group(2)}" if match else tooltip


def all_table_styles() -> list[dict[str, str]]:
    styles = load_styles("table")
    return [*styles["light"], *styles["medium"], *styles["dark"], *styles["default"]]


def default_table_style() -> dict[str, str]:
    return load_styles("table")["default"][0]


def find_table_style_by_id(style_id: str | None) -> dict[str, str]:
    """Frontend ``findTableStyleById``: unknown ids fall back to the default style."""
    if not style_id:
        return default_table_style()
    for style in all_table_styles():
        if style["tooltip"] == style_id or tooltip_to_style_id(style["tooltip"]) == style_id:
            return style
    return default_table_style()


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def resolve_style(kind: str, name: str, arg: str = "style") -> dict[str, str]:
    """Find a style by tooltip, id or short name such as 'Medium 3'; error lists examples."""
    styles = load_styles(kind)
    pool: list[dict[str, str]] = [s for group in ("light", "medium", "dark") for s in styles.get(group, [])]
    wanted: str = _squash(name or "")
    noun: str = {"table": "Table Style", "pivot": "Pivot Style", "slicer": "Slicer Style"}[kind]
    if not wanted:
        raise ExcelToolError(f"{arg}: must not be empty.")
    for style in pool:
        candidates = {_squash(style["tooltip"]), _squash(style.get("id", ""))}
        tail = re.search(rf"{noun} (.+)$", style["tooltip"])
        if tail:
            candidates.add(_squash(tail.group(1)))
            candidates.add(_squash(f"{noun} {tail.group(1)}"))
        if kind == "table":
            candidates.add(_squash(tooltip_to_style_id(style["tooltip"])))
        if kind == "pivot" and tail:
            candidates.add(_squash(f"PivotStyle{tail.group(1)}"))
        if wanted in candidates:
            return style
    # "<colour>, Table Style Medium 2": the style is its group and number; the colour word in front
    # is the app's own label for it and differs from the one desktop Excel uses for the same style.
    numbered = re.search(rf"{noun}\s*(Light|Medium|Dark)\s*(\d+)\s*$", name or "", re.IGNORECASE)
    if numbered:
        tail_wanted: str = _squash(f"{numbered.group(1)} {numbered.group(2)}")
        for style in pool:
            tail = re.search(rf"{noun} (.+)$", style["tooltip"])
            if tail and _squash(tail.group(1)) == tail_wanted:
                return style
    examples: str = "; ".join(s["tooltip"] for s in pool[1:4])
    raise ExcelToolError(
        f"{arg}: '{name}' is not one of the app's {len(pool)} {noun.lower()}s. Use the exact style "
        f"name (examples: {examples}) or its group and number such as 'Medium 2' - call "
        f"list_styles(kind='{kind}') for the full list."
    )


def _body_row_border_color(style: dict[str, str]) -> str:
    for key in ("rowBorderColor", "columnBorder", "outerBorderBottom", "outerBorder", "headerBorderBottom"):
        if style[key] != "none":
            return style[key]
    return "none"


def _set_borders(fmt: dict[str, Any], borders: dict[str, dict[str, Any]]) -> None:
    for side in ("top", "right", "bottom", "left"):
        fmt.pop(f"border_{side}", None)
    for side, data in borders.items():
        fmt[f"border_{side}"] = data


def apply_table_style(
    model: SheetModel,
    style: dict[str, str],
    rect: Rect,
    options: dict[str, Any] | None = None,
    value_overrides: dict[tuple[int, int], Any] | None = None,
    hidden_rows: set[int] | None = None,
) -> int:
    """Bake a table style into the cells of ``rect`` (fill, font colour, bold, borders).

    Returns the number of cells touched; the caller flushes the model.
    """
    opts: dict[str, Any] = options or DEFAULT_TABLE_STYLE_OPTIONS
    overrides = value_overrides or {}
    body_border: str = _body_row_border_color(style)
    touched: int = 0
    for row in range(rect.start_row, rect.end_row + 1):
        for col in range(rect.start_col, rect.end_col + 1):
            cell = model.touch(row, col)
            touched += 1
            is_header: bool = row == rect.start_row
            if is_header and opts.get("headerRow"):
                bg: str = style["headerBackgroundColor"]
            else:
                if hidden_rows:
                    visible_index: int = sum(1 for r in range(rect.start_row + 1, row) if r not in hidden_rows)
                else:
                    visible_index = row - rect.start_row - 1
                data_index: int = visible_index if opts.get("headerRow") else row - rect.start_row
                even_row: bool = data_index % 2 == 0
                even_col: bool = (col - rect.start_col) % 2 == 0
                if opts.get("bandedRows") and opts.get("bandedColumns"):
                    bg = style["evenRowBackgroundColor"] if (even_row or even_col) else style["oddRowBackgroundColor"]
                elif opts.get("bandedRows"):
                    bg = style["evenRowBackgroundColor"] if even_row else style["oddRowBackgroundColor"]
                elif opts.get("bandedColumns"):
                    bg = style["evenRowBackgroundColor"] if even_col else style["oddRowBackgroundColor"]
                else:
                    bg = ""
            header_cell: bool = is_header and bool(opts.get("headerRow"))
            text_color: str = style["headerLineColor"] if header_cell else style["cellLineColor"]
            bold: bool = header_cell or (
                not is_header and bool(opts.get("firstColumn")) and col == rect.start_col
            ) or (not is_header and bool(opts.get("lastColumn")) and col == rect.end_col)
            borders: dict[str, dict[str, Any]] = {}
            if row == rect.start_row:
                top: str = style["headerBorderTop"] if opts.get("headerRow") else style["outerBorder"]
                if top != "none":
                    borders["top"] = {"style": BORDER_THIN, "color": top}
            if row == rect.end_row and not opts.get("totalRow") and style["outerBorderBottom"] != "none":
                borders["bottom"] = {"style": BORDER_THIN, "color": style["outerBorderBottom"]}
            elif row == rect.end_row and opts.get("totalRow") and body_border != "none":
                borders["bottom"] = {"style": BORDER_THIN, "color": body_border}
            elif header_cell and style["headerBorderBottom"] != "none":
                borders["bottom"] = {"style": BORDER_THIN, "color": style["headerBorderBottom"]}
            elif not is_header and body_border != "none":
                borders["bottom"] = {"style": BORDER_THIN, "color": body_border}
            if col == rect.start_col and style["outerBorder"] != "none":
                borders["left"] = {"style": BORDER_THIN, "color": style["outerBorder"]}
            if col == rect.end_col and style["outerBorder"] != "none":
                borders["right"] = {"style": BORDER_THIN, "color": style["outerBorder"]}
            elif style["columnBorder"] != "none":
                borders["right"] = {"style": BORDER_THIN, "color": style["columnBorder"]}
            custom_bg: Any = cell.fmt.get("custom_fill_color")
            cell.fmt["fill_color"] = custom_bg if custom_bg else bg
            if not custom_bg:
                cell.fmt.pop("custom_fill_color", None)
            cell.fmt["font_color"] = text_color
            cell.fmt["font_bold"] = bold
            _set_borders(cell.fmt, borders)
            if (row, col) in overrides:
                cell.v, cell.display = overrides[(row, col)], None
    if opts.get("totalRow"):
        total_row: int = rect.end_row + 1
        separator: str = next(
            (style[k] for k in ("outerBorderBottom", "headerBorderBottom", "outerBorder") if style[k] != "none"),
            style["cellLineColor"],
        )
        for col in range(rect.start_col, rect.end_col + 1):
            cell = model.touch(total_row, col)
            touched += 1
            borders = {}
            if separator != "none":
                borders["top"] = {"style": BORDER_MEDIUM, "color": separator}
            if style["outerBorderBottom"] != "none":
                borders["bottom"] = {"style": BORDER_THIN, "color": style["outerBorderBottom"]}
            if col == rect.start_col and style["outerBorder"] != "none":
                borders["left"] = {"style": BORDER_THIN, "color": style["outerBorder"]}
            if col == rect.end_col and style["outerBorder"] != "none":
                borders["right"] = {"style": BORDER_THIN, "color": style["outerBorder"]}
            elif style["columnBorder"] != "none":
                borders["right"] = {"style": BORDER_THIN, "color": style["columnBorder"]}
            cell.fmt["fill_color"] = style["oddRowBackgroundColor"]
            cell.fmt["font_color"] = style["cellLineColor"]
            cell.fmt["font_bold"] = True
            _set_borders(cell.fmt, borders)
            if (total_row, col) in overrides:
                cell.v, cell.display = overrides[(total_row, col)], None
    return touched


def clear_table_cell(model: SheetModel, row: int, col: int, clear_value: bool = True) -> None:
    """The UI's ``{ v: null, bg: '', fc: '', bl: false, bd: {} }`` reset for a table cell."""
    cell = model.touch(row, col)
    if clear_value:
        cell.v, cell.display = None, None
    cell.fmt["fill_color"] = ""
    cell.fmt["font_color"] = ""
    cell.fmt["font_bold"] = False
    _set_borders(cell.fmt, {})


def hidden_filter_rows(model: SheetModel) -> set[int]:
    state: Any = model.meta.get("filterState") or {}
    rows: Any = state.get("hiddenRows") if isinstance(state, dict) else None
    return {int(r) for r in rows} if isinstance(rows, list) else set()
