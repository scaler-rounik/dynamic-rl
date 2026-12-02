"""Tool registration aggregator."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from excel_mcp.tools import (
    annotation_tools,
    cell_tools,
    chart_tools,
    comment_tools,
    filter_tools,
    format_tools,
    pivot_tools,
    rowcol_tools,
    shape_tools,
    share_tools,
    sheet_tools,
    slicer_tools,
    table_tools,
    validation_tools,
    version_tools,
    workbook_tools,
)

_MODULES = (
    workbook_tools,
    sheet_tools,
    cell_tools,
    format_tools,
    rowcol_tools,
    comment_tools,
    annotation_tools,
    share_tools,
    version_tools,
    table_tools,
    filter_tools,
    pivot_tools,
    shape_tools,
    slicer_tools,
    chart_tools,
    validation_tools,
)


def register_all_tools(mcp: FastMCP) -> None:
    """Register every tool module on the server."""
    for module in _MODULES:
        module.register(mcp)
