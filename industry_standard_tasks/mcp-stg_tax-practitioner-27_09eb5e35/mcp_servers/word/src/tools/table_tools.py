"""Table tools (Table Design and Table Layout ribbons).

* Table Styles gallery / Table Color / style options -> ``setNodeMarkup`` on the table with
  ``getTableNodeAttributes`` (``data-table-id``, ``data-table-style``, ``data-table-color``,
  ``style``, ``class``)
* Cell Shading -> the cell's ``style`` attr gets ``background-color: <c> !important; --cell-custom-bg: <c>``
* Insert Above/Below/Left/Right, Delete Rows/Columns -> prosemirror-tables ``addRow`` /
  ``addColumn`` / ``removeRow`` / ``removeColumn``

Tables are addressed by ``table_index`` (0-based, document order over top-level tables) and
cells by 0-based ``row_index`` / ``col_index`` on the table grid; ``get_table`` shows both.
All changes are saved with ``PATCH /api/blocks/{id}``.
"""

from __future__ import annotations

import logging
import random
import string
import time
from typing import Any

from ..adapters import pm_schema as S
from ..adapters import pm_tables as PT
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, describe, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import DocumentView, NodeRef
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)


def _table_ref(view: DocumentView, table_index: int) -> NodeRef:
    tables = view.tables()
    if isinstance(table_index, bool) or not isinstance(table_index, int):
        raise ValueError("table_index must be an integer")
    if not tables:
        raise ValueError("The document has no tables (add one with add_table)")
    if table_index < 0 or table_index >= len(tables):
        raise ValueError(
            f"table_index={table_index} is out of range: the document has {len(tables)} table(s) "
            f"(valid 0-{len(tables) - 1})"
        )
    return tables[table_index]


def _style_state(table: dict[str, Any]) -> dict[str, Any]:
    """What ``loadTableStateFromDOM`` reads back from a table node."""
    attrs = table.get("attrs") or {}
    classes = set(str(attrs.get("class") or "").split())
    style_id = attrs.get("data-table-style") or "plain-table-1"
    name = next((entry["name"] for entry in ui.TABLE_STYLES if entry["id"] == style_id), None)
    return {
        "style": style_id,
        "style_name": name,
        "accent_color": attrs.get("data-table-color") or None,
        "table_id": attrs.get("data-table-id") or None,
        "options": {argument: css in classes for argument, css in ui.TABLE_OPTION_CLASSES},
    }


def _table_summary(ref: NodeRef, table_index: int) -> dict[str, Any]:
    rows, cols = PT.dimensions(ref.node)
    return {"table_index": table_index, "paragraph_index": ref.top_index, "rows": rows, "columns": cols}


def _new_table_id() -> str:
    # `table-${Date.now()}-${Math.random().toString(36).substring(7)}`
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"table-{int(time.time() * 1000)}-{suffix}"


@tool_errors
async def get_table(filename: str, table_index: int = 0) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        ref = _table_ref(view, table_index)
        table_map = PT.TableMap(ref.node)
        rows_out: list[list[dict[str, Any]]] = []
        for r in range(table_map.height):
            row_cells: list[dict[str, Any]] = []
            seen: set[tuple[int, int]] = set()
            for c in range(table_map.width):
                slot = table_map.grid[r][c]
                if slot is None or slot in seen or slot[0] != r:
                    continue
                seen.add(slot)
                cell = table_map.cell(slot)
                entry: dict[str, Any] = {
                    "row_index": r,
                    "col_index": c,
                    "text": S.node_text(cell),
                    "header": cell.get("type") == "tableHeader",
                }
                colspan = int((cell.get("attrs") or {}).get("colspan") or 1)
                rowspan = int((cell.get("attrs") or {}).get("rowspan") or 1)
                if colspan > 1:
                    entry["colspan"] = colspan
                if rowspan > 1:
                    entry["rowspan"] = rowspan
                shading = PT.cell_shading(cell)
                if shading:
                    entry["shading"] = shading
                row_cells.append(entry)
            rows_out.append(row_cells)
        total = len(view.tables())
    return ok(
        f"Table {table_index}: {table_map.height} row(s) x {table_map.width} column(s)",
        **describe(document),
        **_table_summary(ref, table_index),
        table_count=total,
        style=_style_state(ref.node),
        cells=rows_out,
    )


@tool_errors
async def set_table_style(
    filename: str,
    table_index: int = 0,
    style: str | None = None,
    accent_color: str | None = None,
    header_row: bool | None = None,
    total_row: bool | None = None,
    first_column: bool | None = None,
    last_column: bool | None = None,
    banded_rows: bool | None = None,
    banded_columns: bool | None = None,
) -> str:
    option_args = {
        "header_row": header_row, "total_row": total_row, "first_column": first_column,
        "last_column": last_column, "banded_rows": banded_rows, "banded_columns": banded_columns,
    }
    if style is None and accent_color is None and all(v is None for v in option_args.values()):
        raise ValueError("Pass style, accent_color and/or at least one style option (header_row, banded_rows, ...)")
    chosen = ui.resolve_table_style(style) if style is not None else None
    if accent_color is None:
        colour_change, new_colour = False, None
    elif ui.is_no_color(accent_color):
        colour_change, new_colour = True, None
    else:
        colour_change, new_colour = True, ui.normalize_table_accent_color(accent_color)

    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ref = _table_ref(view, table_index)
        state = _style_state(ref.node)
        style_id = chosen["id"] if chosen else state["style"]
        if style_id not in {entry["id"] for entry in ui.TABLE_STYLES}:
            raise ValueError(
                f"The table currently has style {style_id!r}, which is not one of the gallery styles; pass style "
                "to pick one."
            )
        colour = new_colour if colour_change else state["accent_color"]
        options = dict(state["options"])
        options.update({key: bool(value) for key, value in option_args.items() if value is not None})
        table_id = state["table_id"] or _new_table_id()
        # setNodeMarkup(tablePos, undefined, getTableNodeAttributes(state)) replaces the attrs
        ref.node["attrs"] = S.with_defaults("table", ui.table_node_attributes(table_id, style_id, colour, options))
        saved = await save_document(api, view)
        new_state = _style_state(ref.node)
    return ok(
        f"Table {table_index} styled as {new_state['style']} ({new_state['style_name']})",
        **changed_blocks(view, saved),
        **_table_summary(ref, table_index),
        style=new_state,
        attrs=ref.node["attrs"],
    )


@tool_errors
async def set_table_cell_shading(
    filename: str,
    color: str,
    table_index: int = 0,
    row_index: int = 0,
    col_index: int = 0,
    end_row_index: int | None = None,
    end_col_index: int | None = None,
) -> str:
    value = None if ui.is_no_color(color) else ui.normalize_cell_shading_color(color)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ref = _table_ref(view, table_index)
        table_map = PT.TableMap(ref.node)
        last_row = row_index if end_row_index is None else end_row_index
        last_col = col_index if end_col_index is None else end_col_index
        for name, number, size, what in (
            ("row_index", row_index, table_map.height, "row"),
            ("end_row_index", last_row, table_map.height, "row"),
            ("col_index", col_index, table_map.width, "column"),
            ("end_col_index", last_col, table_map.width, "column"),
        ):
            PT._check_index(number, size, name, what)
        if last_row < row_index or last_col < col_index:
            raise ValueError("end_row_index / end_col_index must not be smaller than row_index / col_index")
        shaded: list[dict[str, Any]] = []
        seen: set[tuple[int, int]] = set()
        for r in range(row_index, last_row + 1):
            for c in range(col_index, last_col + 1):
                slot = table_map.grid[r][c]
                if slot is None or slot in seen:
                    continue
                seen.add(slot)
                cell = table_map.cell(slot)
                PT.set_cell_shading(cell, value)
                shaded.append({"row_index": r, "col_index": c, "text": S.node_text(cell)[:60], "style": cell["attrs"].get("style")})
        saved = await save_document(api, view)
    message = f"Shading {value} applied to {len(shaded)} cell(s)" if value else f"Shading removed from {len(shaded)} cell(s)"
    return ok(message, **changed_blocks(view, saved), **_table_summary(ref, table_index), color=value, cells=shaded)


async def _edit_structure(filename: str, table_index: int, edit: Any, message: str) -> str:
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ref = _table_ref(view, table_index)
        before = PT.dimensions(ref.node)
        edit(ref.node)
        saved = await save_document(api, view)
    return ok(
        message,
        **changed_blocks(view, saved),
        **_table_summary(ref, table_index),
        rows_before=before[0],
        columns_before=before[1],
    )


def _position(value: str, first: tuple[str, ...], second: tuple[str, ...], argument: str) -> bool:
    """True when *value* names the 'after' side (below / right)."""
    key = (value or "").strip().lower()
    if key in second:
        return True
    if key in first:
        return False
    raise ValueError(f"{argument}={value!r} must be '{first[0]}' or '{second[0]}'")


@tool_errors
async def insert_table_row(filename: str, table_index: int = 0, row_index: int = 0, position: str = "below") -> str:
    after = _position(position, ("above", "before"), ("below", "after"), "position")

    def edit(table: dict[str, Any]) -> None:
        height, _width = PT.dimensions(table)
        PT._check_index(row_index, height, "row_index", "row")
        PT.add_row(table, row_index + 1 if after else row_index)

    where = "below" if after else "above"
    return await _edit_structure(filename, table_index, edit, f"Row inserted {where} row {row_index}")


@tool_errors
async def insert_table_column(filename: str, table_index: int = 0, col_index: int = 0, position: str = "right") -> str:
    after = _position(position, ("left", "before"), ("right", "after"), "position")

    def edit(table: dict[str, Any]) -> None:
        _height, width = PT.dimensions(table)
        PT._check_index(col_index, width, "col_index", "column")
        PT.add_column(table, col_index + 1 if after else col_index)

    where = "to the right of" if after else "to the left of"
    return await _edit_structure(filename, table_index, edit, f"Column inserted {where} column {col_index}")


@tool_errors
async def delete_table_row(filename: str, table_index: int = 0, row_index: int = 0) -> str:
    return await _edit_structure(
        filename, table_index, lambda table: PT.remove_row(table, row_index), f"Row {row_index} deleted"
    )


@tool_errors
async def delete_table_column(filename: str, table_index: int = 0, col_index: int = 0) -> str:
    return await _edit_structure(
        filename, table_index, lambda table: PT.remove_column(table, col_index), f"Column {col_index} deleted"
    )
