"""Table structure edits, following prosemirror-tables.

The Table Layout ribbon calls TipTap's ``addRowBefore/After``, ``addColumnBefore/After``,
``deleteRow`` and ``deleteColumn``.  Those are implemented by prosemirror-tables on top of a
``TableMap`` (a width x height grid that knows which cell covers which slot, so merged cells
are handled).  The functions here do the same work directly on the table's TipTap JSON:
:class:`TableMap` builds the grid, and the edit functions mirror ``addRow``, ``addColumn``,
``removeRow`` and ``removeColumn`` from ``prosemirror-tables/src/commands.ts``.
"""

from __future__ import annotations

import copy
from typing import Any

from . import pm_schema as S


def _span(cell: dict[str, Any], key: str) -> int:
    try:
        value = int((cell.get("attrs") or {}).get(key) or 1)
    except (TypeError, ValueError):
        value = 1
    return max(1, value)


def rows_of(table: dict[str, Any]) -> list[dict[str, Any]]:
    return [row for row in table.get("content") or [] if row.get("type") == "tableRow"]


def cells_of(row: dict[str, Any]) -> list[dict[str, Any]]:
    return [cell for cell in row.get("content") or [] if cell.get("type") in S.CELL_TYPES]


class TableMap:
    """Grid of ``(row_index, cell_index_in_row)`` slots; a merged cell fills several slots."""

    def __init__(self, table: dict[str, Any]) -> None:
        self.table = table
        self.rows = rows_of(table)
        self.height = len(self.rows)
        grid: list[list[tuple[int, int] | None]] = [[] for _ in range(self.height)]
        for r, row in enumerate(self.rows):
            col = 0
            for c, cell in enumerate(cells_of(row)):
                while col < len(grid[r]) and grid[r][col] is not None:
                    col += 1
                colspan, rowspan = _span(cell, "colspan"), _span(cell, "rowspan")
                for dr in range(rowspan):
                    if r + dr >= self.height:
                        break
                    line = grid[r + dr]
                    while len(line) < col + colspan:
                        line.append(None)
                    for dc in range(colspan):
                        line[col + dc] = (r, c)
                col += colspan
        self.width = max((len(line) for line in grid), default=0)
        for line in grid:
            while len(line) < self.width:
                line.append(None)
        self.grid = grid

    def cell(self, slot: tuple[int, int] | None) -> dict[str, Any] | None:
        if slot is None:
            return None
        return cells_of(self.rows[slot[0]])[slot[1]]

    def cell_at(self, row: int, col: int) -> dict[str, Any] | None:
        return self.cell(self.grid[row][col])

    def start_col(self, slot: tuple[int, int]) -> int:
        """Left-most grid column of the cell in its first row (``map.colCount``)."""
        return self.grid[slot[0]].index(slot)

    def row_is_header(self, row: int) -> bool:
        cells = [self.cell_at(row, col) for col in range(self.width)]
        return bool(cells) and all(cell is not None and cell.get("type") == "tableHeader" for cell in cells)

    def column_is_header(self, col: int) -> bool:
        cells = [self.cell_at(row, col) for row in range(self.height)]
        return bool(cells) and all(cell is not None and cell.get("type") == "tableHeader" for cell in cells)

    def insert_index(self, row: int, col: int) -> int:
        """Index in row *row*'s cell list of the first cell that starts in this row at or
        after grid column *col* (``map.positionAt``); the row's length when there is none."""
        for c in range(col, self.width):
            slot = self.grid[row][c]
            if slot is not None and slot[0] == row and self.start_col(slot) == c:
                return slot[1]
        return len(cells_of(self.rows[row]))


def dimensions(table: dict[str, Any]) -> tuple[int, int]:
    table_map = TableMap(table)
    return table_map.height, table_map.width


def _check_index(value: int, size: int, name: str, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if size == 0:
        raise ValueError(f"The table has no {what}s")
    if value < 0 or value >= size:
        raise ValueError(f"{name}={value} is out of range: the table has {size} {what}(s) (valid 0-{size - 1})")


def _add_colspan(attrs: dict[str, Any], pos: int, n: int = 1) -> dict[str, Any]:
    result = dict(attrs)
    result["colspan"] = int(attrs.get("colspan") or 1) + n
    if result.get("colwidth"):
        widths = list(result["colwidth"])
        for _ in range(n):
            widths.insert(pos, 0)
        result["colwidth"] = widths
    return result


def _remove_colspan(attrs: dict[str, Any], pos: int, n: int = 1) -> dict[str, Any]:
    result = dict(attrs)
    result["colspan"] = int(attrs.get("colspan") or 1) - n
    if result.get("colwidth"):
        widths = list(result["colwidth"])
        del widths[pos:pos + n]
        result["colwidth"] = widths if any(w > 0 for w in widths) else None
    return result


def add_row(table: dict[str, Any], row: int) -> None:
    """Insert an empty row so that it becomes row index *row* (``addRow``)."""
    table_map = TableMap(table)
    ref_row: int | None = -1 if row > 0 else 0
    if table_map.row_is_header(row + ref_row):
        ref_row = None if row in (0, table_map.height) else 0
    new_cells: list[dict[str, Any]] = []
    col = 0
    while col < table_map.width:
        slot = table_map.grid[row][col] if row < table_map.height else None
        above = table_map.grid[row - 1][col] if row > 0 else None
        if 0 < row < table_map.height and slot is not None and slot == above:
            # covered by a cell spanning down from above: that cell grows by one row
            cell = table_map.cell(slot)
            attrs = S.ensure_attrs(cell)
            attrs["rowspan"] = _span(cell, "rowspan") + 1
            col += _span(cell, "colspan")
            continue
        if ref_row is None:
            cell_type = "tableCell"
        else:
            reference = table_map.cell_at(row + ref_row, col)
            cell_type = reference.get("type") if reference is not None else "tableCell"
        new_cells.append(S.new_cell(cell_type))
        col += 1
    new_row: dict[str, Any] = {"type": "tableRow", "content": new_cells}
    content = table.setdefault("content", [])
    if row < table_map.height:
        at = content.index(table_map.rows[row])
    elif table_map.rows:
        at = content.index(table_map.rows[-1]) + 1
    else:
        at = len(content)
    content.insert(at, new_row)


def add_column(table: dict[str, Any], col: int) -> None:
    """Insert an empty column so that it becomes column index *col* (``addColumn``)."""
    table_map = TableMap(table)
    ref_col: int | None = -1 if col > 0 else 0
    if table_map.column_is_header(col + ref_col):
        ref_col = None if col in (0, table_map.width) else 0
    inserts: list[tuple[int, int, dict[str, Any]]] = []  # (row, index in row, cell)
    row = 0
    while row < table_map.height:
        slot = table_map.grid[row][col] if col < table_map.width else None
        left = table_map.grid[row][col - 1] if col > 0 else None
        if 0 < col < table_map.width and slot is not None and slot == left:
            # inside a column-spanning cell: widen it
            cell = table_map.cell(slot)
            cell["attrs"] = _add_colspan(S.ensure_attrs(cell), col - table_map.start_col(slot))
            row += _span(cell, "rowspan")
            continue
        if ref_col is None:
            cell_type = "tableCell"
        else:
            reference = table_map.cell_at(row, col + ref_col)
            cell_type = reference.get("type") if reference is not None else "tableCell"
        index = table_map.insert_index(row, col) if col < table_map.width else len(cells_of(table_map.rows[row]))
        inserts.append((row, index, S.new_cell(cell_type)))
        row += 1
    for row_index, index, cell in inserts:
        row_node = table_map.rows[row_index]
        cells = cells_of(row_node)
        content = row_node.setdefault("content", [])
        at = content.index(cells[index]) if index < len(cells) else len(content)
        content.insert(at, cell)


def remove_row(table: dict[str, Any], row: int) -> None:
    """Delete row *row* (``removeRow``); refuses to delete the only row, like ``deleteRow``."""
    table_map = TableMap(table)
    _check_index(row, table_map.height, "row_index", "row")
    if table_map.height == 1:
        raise ValueError("Cannot delete the only row of a table (the editor refuses this too); delete the table instead.")
    moves: list[tuple[int, dict[str, Any]]] = []  # (grid column, cell copy to place in the next row)
    seen: set[tuple[int, int]] = set()
    col = 0
    while col < table_map.width:
        slot = table_map.grid[row][col]
        if slot is None or slot in seen:
            col += 1
            continue
        seen.add(slot)
        cell = table_map.cell(slot)
        above = table_map.grid[row - 1][col] if row > 0 else None
        below = table_map.grid[row + 1][col] if row + 1 < table_map.height else None
        if row > 0 and slot == above:
            # starts above: just one row shorter
            S.ensure_attrs(cell)["rowspan"] = _span(cell, "rowspan") - 1
        elif below is not None and slot == below:
            # continues below: move it down, one row shorter
            moved = copy.deepcopy(cell)
            S.ensure_attrs(moved)["rowspan"] = _span(cell, "rowspan") - 1
            moves.append((col, moved))
        col += _span(cell, "colspan")
    if moves:
        next_row = table_map.rows[row + 1]
        next_cells = cells_of(next_row)
        content = next_row.setdefault("content", [])
        # place from right to left so earlier insert positions stay valid
        for col_index, moved in sorted(moves, key=lambda item: -item[0]):
            index = table_map.insert_index(row + 1, col_index)
            at = content.index(next_cells[index]) if index < len(next_cells) else len(content)
            content.insert(at, moved)
    table["content"].remove(table_map.rows[row])


def remove_column(table: dict[str, Any], col: int) -> None:
    """Delete column *col* (``removeColumn``); refuses to delete the only column."""
    table_map = TableMap(table)
    _check_index(col, table_map.width, "col_index", "column")
    if table_map.width == 1:
        raise ValueError("Cannot delete the only column of a table (the editor refuses this too); delete the table instead.")
    row = 0
    while row < table_map.height:
        slot = table_map.grid[row][col]
        if slot is None:
            row += 1
            continue
        cell = table_map.cell(slot)
        left = table_map.grid[row][col - 1] if col > 0 else None
        right = table_map.grid[row][col + 1] if col + 1 < table_map.width else None
        if slot in (left, right):
            cell["attrs"] = _remove_colspan(S.ensure_attrs(cell), col - table_map.start_col(slot))
        else:
            table_map.rows[slot[0]]["content"].remove(cell)
        row += _span(cell, "rowspan")


# ---------------------------------------------------------------------------
# cell style (shading)
# ---------------------------------------------------------------------------

def parse_style(style: str | None) -> dict[str, str]:
    """Parse an inline style string the way ``applyCellShading`` does (order preserved)."""
    out: dict[str, str] = {}
    for part in (style or "").split(";"):
        pieces = part.split(":")
        if len(pieces) >= 2:
            out[pieces[0].strip()] = ":".join(pieces[1:]).strip()
    return out


def format_style(style_map: dict[str, str]) -> str:
    return "; ".join(f"{key}: {value}" for key, value in style_map.items())


def set_cell_shading(cell: dict[str, Any], color: str | None) -> None:
    """Cell Shading: set (or with ``None`` remove) the cell's background in its ``style`` attr."""
    attrs = S.ensure_attrs(cell)
    style_map = parse_style(attrs.get("style"))
    if color is None:
        style_map.pop("background-color", None)
        style_map.pop("--cell-custom-bg", None)
    else:
        style_map["background-color"] = f"{color} !important"
        style_map["--cell-custom-bg"] = color
    attrs["style"] = format_style(style_map)


def cell_shading(cell: dict[str, Any]) -> str | None:
    style_map = parse_style((cell.get("attrs") or {}).get("style"))
    value = style_map.get("--cell-custom-bg") or style_map.get("background-color")
    if not value:
        return None
    return value.replace("!important", "").strip()
