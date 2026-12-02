"""Argument names: the aliases a tool accepts, and what happens to a name it does not have.

Sibling tools grew slightly different names for the same thing (``row`` on set_row_height,
``start_row`` on hide_rows). The schema of each tool still shows one name; a call that uses
the sibling's name for it is understood as well, as long as the tool's own name is not also
given. A name that is neither is refused with the list of names the tool takes, because an
argument that is silently dropped changes what the call does (an ``end_row`` spelled
``last_row`` would set one row instead of a block) without the caller seeing it.
"""

from __future__ import annotations

from typing import Any

from excel_mcp.errors import ExcelToolError

# Accepted on every tool that has the canonical name: {alias: canonical}.
_COMMON: dict[str, str] = {
    "sheet": "sheet_id", "worksheet_id": "sheet_id",
    "workbook": "workbook_id", "book_id": "workbook_id",
    "cell_range": "range", "range_a1": "range", "a1_range": "range",
    "cell_ref": "cell", "address": "cell", "cell_address": "cell",
    "table": "table_name", "pivot_table": "pivot_table_name", "pivot_name": "pivot_table_name",
    "last_row": "end_row", "last_column": "end_column", "end_col": "end_column", "col": "column",
}

# Per tool: the name a sibling tool uses for the same argument.
_PER_TOOL: dict[str, dict[str, str]] = {
    "read_cells": {"cells": "range", "include_formats": "include_formatting", "include_format": "include_formatting",
                   "include_notes": "include_annotations", "include_comments": "include_annotations",
                   "include_hidden_rows": "include_hidden", "show_hidden": "include_hidden"},
    "find_cells": {"text": "query", "search": "query", "find": "query"},
    "list_workbooks": {"query": "search", "title": "search"},
    "list_users": {"query": "search"},
    "set_cell_value": {"range": "cell"},
    "set_cell_formula": {"range": "cell", "value": "formula"},
    "set_cell_values": {"cell": "start_cell", "range": "start_cell", "top_left": "start_cell",
                        "rows": "values", "data": "values"},
    "clear_cells": {"cell": "range", "cells": "range"},
    "format_cells": {"cell": "range", "cells": "range", "background_color": "fill_color",
                     "bg_color": "fill_color", "text_color": "font_color", "align": "horizontal_align",
                     "wrap": "wrap_text", "decimals": "decimal_places", "format": "number_format"},
    "set_row_height": {"start_row": "row"},
    "set_column_width": {"start_column": "column"},
    "hide_rows": {"row": "start_row"},
    "unhide_rows": {"row": "start_row"},
    "insert_rows": {"row": "at_row", "start_row": "at_row"},
    "insert_columns": {"column": "at_column", "start_column": "at_column"},
    "create_workbook": {"name": "title"},
    "rename_workbook": {"new_title": "title", "name": "title", "new_name": "title"},
    "duplicate_workbook": {"title": "new_title", "name": "new_title", "new_name": "new_title"},
    "create_sheet": {"title": "name", "sheet_name": "name"},
    "rename_sheet": {"new_name": "name", "title": "name", "sheet_name": "name"},
    "move_sheet": {"index": "new_index", "position": "new_index"},
    "create_comment": {"text": "content", "comment": "content"},
    "set_note": {"text": "content", "note": "content"},
    "set_shape_text": {"content": "text"},
    "rename_table": {"name": "new_name"},
    "rename_pivot_table": {"name": "new_name"},
    "resize_table": {"range": "new_range"},
    "create_table": {"style_name": "style", "table_style": "style"},
    "apply_table_style": {"style_name": "style", "table_style": "style"},
    "set_pivot_table_style": {"style_name": "style"},
    "create_pivot_table": {"sheet_id": "source_sheet_id", "range": "source_range", "data_range": "source_range"},
    "insert_chart": {"range": "data_range", "source_range": "data_range", "type": "chart_type"},
    "update_chart": {"range": "data_range"},
    "filter_column": {"selected_values": "values"},
    "set_slicer_selection": {"values": "selected_values"},
    "filter_pivot_table": {"values": "selected_values", "column": "field"},
    "set_data_validation": {"type": "allow_type", "cell": "range"},
    "clear_data_validation": {"cell": "range"},
    "check_cell_input": {"range": "cell"},
    "share_workbook": {"user_email": "email", "role": "permission"},
    "update_share_permission": {"role": "permission"},
    "list_styles": {"type": "kind", "style_kind": "kind"},
}

# Context a caller may send along although the tool does not need it: dropped, never an error.
_HARMLESS: frozenset[str] = frozenset({"workbook_id", "sheet_name", "workbook_title"})


def normalise(tool: str, declared: list[str], arguments: dict[str, Any] | None) -> dict[str, Any]:
    """``arguments`` with aliases mapped to the tool's own names; unknown names are refused."""
    given: dict[str, Any] = dict(arguments or {})
    names: set[str] = set(declared)
    out: dict[str, Any] = {}
    unknown: list[str] = []
    for key, value in given.items():
        if key in names:
            out[key] = value
            continue
        target: str | None = _PER_TOOL.get(tool, {}).get(key) or _COMMON.get(key)
        if target is not None and target in names:
            if target in given:
                if given[target] != value:
                    raise ExcelToolError(
                        f"Invalid arguments for {tool} - '{key}' and '{target}' are the same argument and "
                        f"were given different values; pass only '{target}'."
                    )
                continue
            out[target] = value
            continue
        if key in _HARMLESS:
            continue
        unknown.append(key)
    if unknown:
        listed: str = ", ".join(declared) or "none"
        raise ExcelToolError(
            f"Invalid arguments for {tool} - unknown argument{'s' if len(unknown) > 1 else ''} "
            f"{', '.join(repr(u) for u in unknown)}; nothing was done. {tool} takes: {listed}."
        )
    return out


def aliases_for(tool: str, declared: list[str]) -> dict[str, str]:
    """The aliases that apply to one tool (for the documentation and the validation)."""
    names: set[str] = set(declared)
    found: dict[str, str] = {a: c for a, c in _COMMON.items() if c in names and a not in names}
    found.update({a: c for a, c in _PER_TOOL.get(tool, {}).items() if c in names and a not in names})
    return found
