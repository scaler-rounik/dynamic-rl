"""Reading a sheet's stored cells through the viewport route, in windows.

``GET /api/cells/sheet/{id}/viewport`` is the route the UI reads cells with. The suite's pinned
build answers at most ``VIEWPORT_WINDOW_ROWS`` rows per call (``cell_service.MAX_VIEWPORT_ROWS``;
an earlier build answers any span), so every read of more rows goes window by window.
"""

from __future__ import annotations

from typing import Any

from excel_mcp.client import backend, sheet_ref

VIEWPORT_MAX_COL: int = 16_383
# The pinned backend answers at most this many rows per viewport read.
VIEWPORT_WINDOW_ROWS: int = 10_001
# A sheet whose stored cells span more than this (rows x columns) is "large": read_cells reads
# only the rows it returns and get_workbook summarises it without reading every cell.
LARGE_SHEET_CELLS: int = 50_000


async def fetch_sheet_cells(sheet_id: str, include_formats: bool = True) -> dict[str, Any]:
    """Every stored cell of a sheet with its row / column metadata and formats.

    ``GET /api/cells/sheet/{id}/viewport`` in windows of ``VIEWPORT_WINDOW_ROWS`` rows: the
    pinned build caps one viewport at that many rows (an earlier build answers any span), so
    a sheet taller than that is read window by window, as far as its last used row
    (``total_rows``). Returns the viewport shape with everything merged.
    """
    merged: dict[str, Any] = {"cells": [], "row_metadata": {}, "col_metadata": {}, "formats": {}}
    top: int = 0
    while True:
        bottom: int = top + VIEWPORT_WINDOW_ROWS - 1
        page: dict[str, Any] = await backend.get(
            f"/cells/sheet/{sheet_ref(sheet_id)}/viewport",
            top=top, left=0, bottom=bottom, right=VIEWPORT_MAX_COL,
            include_formats="true" if include_formats else "false",
        )
        merged["cells"].extend(page.get("cells") or [])
        merged["row_metadata"].update(page.get("row_metadata") or {})
        merged["col_metadata"].update(page.get("col_metadata") or {})
        merged["formats"].update(page.get("formats") or {})
        merged["total_rows"] = page.get("total_rows")
        merged["total_cols"] = page.get("total_cols")
        total_rows: int = int(page.get("total_rows") or 0)
        if bottom + 1 >= total_rows:
            return merged
        top = bottom + 1


async def sheet_extent(sheet_id: str) -> tuple[int, int]:
    """``(rows, columns)`` the sheet's stored cells span, from a one-cell viewport read."""
    page: dict[str, Any] = await backend.get(
        f"/cells/sheet/{sheet_ref(sheet_id)}/viewport", top=0, left=0, bottom=0, right=0, include_formats="false",
    )
    return int(page.get("total_rows") or 0), int(page.get("total_cols") or 0)


async def fetch_cell_window(
    sheet_id: str, first_row: int, last_row: int, first_col: int, last_col: int, include_formats: bool = True,
) -> dict[str, Any]:
    """The stored cells of a block of rows and columns (viewport reads of at most
    ``VIEWPORT_WINDOW_ROWS`` rows), with the row metadata of those rows and the column
    metadata of those columns."""
    merged: dict[str, Any] = {"cells": [], "row_metadata": {}, "col_metadata": {}, "formats": {}}
    top: int = first_row
    while top <= last_row:
        bottom: int = min(last_row, top + VIEWPORT_WINDOW_ROWS - 1)
        page: dict[str, Any] = await backend.get(
            f"/cells/sheet/{sheet_ref(sheet_id)}/viewport", top=top, left=first_col, bottom=bottom, right=last_col,
            include_formats="true" if include_formats else "false",
        )
        merged["cells"].extend(page.get("cells") or [])
        merged["row_metadata"].update(page.get("row_metadata") or {})
        merged["col_metadata"].update(page.get("col_metadata") or {})
        merged["formats"].update(page.get("formats") or {})
        top = bottom + 1
    return merged
