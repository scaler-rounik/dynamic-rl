"""Formatting by character position, by table cell and by occurrence.

These are the server's original formatting tools.  They address text by position
(``format_text``), by table cell (``format_table_cell_text``) or by every occurrence
(``format_all_occurrences``) and write the marks the Home ribbon writes
(``text_format_tools.build_mark_steps``); the page is saved with ``PATCH /api/blocks/{id}``.
A flag left out keeps the formatting as it is, ``true`` adds it and ``false`` removes it.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_build as PB
from ..adapters import pm_schema as S
from ..adapters import pm_tables as PT
from ..adapters import pm_text as T
from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..client.backend_api import BackendAPI
from .text_format_tools import build_mark_steps, select_ranges

logger = logging.getLogger(__name__)


def _transform(bold: Any, italic: Any, underline: Any, color: Any, font_size: Any, font_name: Any, strikethrough: Any = None):
    steps, applied = build_mark_steps(
        bold=bold, italic=italic, underline=underline, strikethrough=strikethrough,
        font_color=color, font_family=font_name, font_size=font_size,
    )

    def transform(marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for step in steps:
            marks = step(marks)
        return marks

    return transform, applied


@tool_errors
async def format_text(
    filename: str,
    paragraph_index: int,
    start_pos: int,
    end_pos: int,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    color: str | None = None,
    font_size: float | None = None,
    font_name: str | None = None,
) -> str:
    transform, applied = _transform(bold, italic, underline, color, font_size, font_name)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        ref = view.top_ref(paragraph_index)
        if not S.is_textblock(ref.node):
            raise ValueError(
                f"Block {paragraph_index} is a '{ref.type}', not a paragraph or heading, so it has no single run of "
                "character positions. Use apply_text_formatting (text=...) or format_all_occurrences instead."
            )
        text = T.visible_text(ref.node)
        for name, value in (("start_pos", start_pos), ("end_pos", end_pos)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
        if not (0 <= start_pos < end_pos <= len(text)):
            raise ValueError(
                f"start_pos={start_pos} / end_pos={end_pos} is not a range inside the paragraph, which has "
                f"{len(text)} character(s) (need 0 <= start_pos < end_pos <= {len(text)})"
            )
        T.update_marks(ref.node, start_pos, end_pos, transform)
        saved = await save_document(api, view)
    return ok(
        f"Text formatted successfully at paragraph {paragraph_index}, positions {start_pos}-{end_pos}",
        **changed_blocks(view, saved),
        formatted_text=text[start_pos:end_pos],
        applied=applied,
    )


@tool_errors
async def format_table_cell_text(
    filename: str,
    table_index: int,
    row_index: int,
    col_index: int,
    text_content: str | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    color: str | None = None,
    font_size: float | None = None,
    font_name: str | None = None,
) -> str:
    has_format = any(v is not None for v in (bold, italic, underline, color, font_size, font_name))
    if text_content is None and not has_format:
        raise ValueError("Pass text_content (new cell text) and/or at least one formatting option")
    transform, applied = _transform(bold, italic, underline, color, font_size, font_name) if has_format else (None, {})
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        tables = view.tables()
        if isinstance(table_index, bool) or not isinstance(table_index, int) or not (0 <= table_index < len(tables)):
            raise ValueError(
                f"No table found at table_index {table_index}: the document has {len(tables)} table(s)"
                + (f" (valid 0-{len(tables) - 1})" if tables else "")
            )
        table_map = PT.TableMap(tables[table_index].node)
        PT._check_index(row_index, table_map.height, "row_index", "row")
        PT._check_index(col_index, table_map.width, "col_index", "column")
        cell = table_map.cell_at(row_index, col_index)
        if cell is None:
            raise ValueError(f"No cell at row {row_index}, col {col_index}")
        if text_content is not None:
            marks = transform([]) if transform else []
            cell["content"] = PB.paragraphs(str(text_content), marks)
        elif transform is not None:
            for child in cell.get("content") or []:
                if S.is_textblock(child):
                    length = len(T.visible_text(child))
                    if length:
                        T.update_marks(child, 0, length, transform)
        saved = await save_document(api, view)
    return ok(
        f"Cell text formatted at row {row_index}, col {col_index}",
        **changed_blocks(view, saved),
        table_index=table_index,
        row_index=row_index,
        col_index=col_index,
        cell_text=S.node_text(cell),
        applied=applied,
    )


@tool_errors
async def format_all_occurrences(
    filename: str,
    text_to_format: str,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    color: str | None = None,
    font_size: float | None = None,
    font_name: str | None = None,
    match_case: bool = True,
    occurrence_index: int | None = None,
) -> str:
    if not isinstance(text_to_format, str) or text_to_format == "":
        raise ValueError("text_to_format must not be empty")
    transform, applied = _transform(bold, italic, underline, color, font_size, font_name)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        ranges, found = select_ranges(view, text_to_format, None, occurrence_index, match_case)
        for ref, start, end in ranges:
            T.update_marks(ref.node, start, end, transform)
        saved = await save_document(api, view)
    return ok(
        f"Formatted {len(ranges)} occurrence(s) of '{text_to_format}'",
        **changed_blocks(view, saved),
        formatted_count=len(ranges),
        total_found=found,
        applied=applied,
    )
