"""Tools that write whole blocks: headings, paragraphs, lists, tables, page breaks.

Every tool loads the document's pages over HTTP (``GET /api/blocks/document/{id}``), edits
the page JSON and stores it with the editor's own save route (``PATCH /api/blocks/{id}``, or
``POST /api/blocks`` for the first page of a document that has none yet).  New blocks are
built in ``adapters/pm_build`` with the node types, attributes and mark shapes the editor
writes, so a heading, checklist or table made here is stored like one typed in the UI.

``paragraph_index`` / ``target_paragraph_index`` are top-level block indexes as listed by
``get_document_structure``.  Each tool acts on exactly one document.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_build as PB
from ..adapters import pm_render as R
from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import DocumentView
from ..adapters.pm_search import not_found_hint
from ..adapters.rl_constraints import validate_header_style, validate_heading_level, validate_position
from ..client.backend_api import BackendAPI
from .text_format_tools import build_mark_steps

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------

def new_text_marks(
    *,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    strikethrough: bool | None = None,
    color: str | None = None,
    font_size: float | str | None = None,
    font_name: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Marks for newly written text, validated like the Home ribbon validates them."""
    wanted = {
        "bold": bold or None, "italic": italic or None, "underline": underline or None,
        "strikethrough": strikethrough or None, "font_color": color,
        "font_family": font_name, "font_size": font_size,
    }
    if all(value is None for value in wanted.values()):
        return [], {}
    steps, applied = build_mark_steps(**wanted)
    marks: list[dict[str, Any]] = []
    for step in steps:
        marks = step(marks)
    return marks, applied


HEADING_BOLD_NOTE = (
    "Stored as the Styles gallery stores a heading: no bold mark on the text (the editor draws Heading 1-3 bold "
    "from the style). bold=true stores the text itself as bold."
)

MIXED_FORMAT_NOTE = (
    "{n} replacement(s) covered text in more than one format (for example a bold label followed by plain text). As "
    "in the editor's Replace, each replacement took the format of the first replaced character. To keep the rest as "
    "it was, replace only the words that change."
)


def replace_matches(matches: list[tuple[Any, int, int]], replacement: str) -> tuple[list[dict[str, Any]], int]:
    """Replace every ``(textblock, start, end)`` match, last first so offsets stay valid.

    Returns what was replaced (in document order) and how many of the matches ran over
    differently formatted text.
    """
    replaced: list[dict[str, Any]] = []
    mixed = 0
    for ref, start, end in reversed(matches):
        entry: dict[str, Any] = {
            "paragraph_index": ref.top_index,
            "replaced_text": T.visible_text(ref.node)[start:end],
        }
        formats = T.range_mark_sets(ref.node, start, end)
        if len(formats) > 1:
            mixed += 1
            entry["mixed_formatting"] = True
            entry["format_taken"] = sorted(mark.get("type", "") for mark in formats[0]) or ["none"]
        replaced.append(entry)
        T.replace_range(ref.node, start, end, replacement)
    replaced.reverse()
    return replaced, mixed


def index_of(view: DocumentView, node: dict[str, Any]) -> int | None:
    for ref in view.top_level():
        if ref.node is node:
            return ref.top_index
    return None


def _preview(text: str, limit: int = 120) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def styled_blocks(text: str, style: str | None, marks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str | None]:
    """Blocks for *text* in a Styles gallery style (``None`` = plain paragraphs).

    Normal / No Spacing / Title / Subtitle / List Paragraph give paragraphs carrying that
    ``styleName``; Heading 1-4 give a heading; Quote wraps the paragraphs in a block quote;
    a character style (Emphasis, Strong, ...) marks the text.
    """
    if style is None or str(style).strip() == "":
        return PB.paragraphs(text, marks), None
    label, kind, value = ui.resolve_text_style(style)
    if kind == "heading":
        return [PB.heading(text, int(value), marks)], label
    if kind == "character":
        mark = {"type": "characterStyle", "attrs": {"charStyle": value}}
        return PB.paragraphs(text, S.add_mark(marks, mark)), label
    if kind == "quote":
        return [{"type": "blockquote", "attrs": S.with_defaults("blockquote"), "content": PB.paragraphs(text, marks)}], label
    return PB.paragraphs(text, marks, {"styleName": value}), label


async def _place(
    filename: str,
    blocks_for: Any,
    message: str,
    target_text: str | None = None,
    target_paragraph_index: int | None = None,
    position: str = "after",
    **extra: Any,
) -> str:
    """Append *blocks* at the end of the document, or put them next to a target block."""
    after = validate_position(position) == "after"
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        blocks = blocks_for(view)
        target = PB.find_top_block(view, target_text, target_paragraph_index)
        if target is None:
            PB.append_blocks(view, blocks)
        else:
            PB.insert_blocks_near(target, blocks, after)
        saved = await save_document(api, view)
        first = index_of(view, blocks[0])
    return ok(
        message,
        **changed_blocks(view, saved),
        paragraph_index=first,
        blocks_added=len(blocks),
        block_count=view.top_count(),
        **extra,
    )


# ---------------------------------------------------------------------------
# add_* (append at the end of the document)
# ---------------------------------------------------------------------------

@tool_errors
async def add_heading(
    filename: str,
    text: str,
    level: int = 1,
    font_name: str | None = None,
    font_size: float | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    border_bottom: bool = False,
) -> str:
    validated_level = validate_heading_level(level)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must not be empty")
    marks, applied = new_text_marks(bold=bold, italic=italic, font_size=font_size, font_name=font_name)
    extra: dict[str, Any] = {"level": validated_level, "text": _preview(text), "bold_mark": bool(applied.get("bold"))}
    if applied:
        extra["formatting"] = applied
    notes: list[str] = []
    if border_bottom:
        notes.append(
            "border_bottom was ignored: headings cannot carry borders in this editor. Put a border on a "
            "paragraph with set_paragraph_borders."
        )
    if not applied.get("bold"):
        notes.append(HEADING_BOLD_NOTE)
    if notes:
        extra["note"] = " ".join(notes)
    return await _place(filename, lambda _view: [PB.heading(text, validated_level, marks)],
                        "Heading added successfully", **extra)


@tool_errors
async def add_paragraph(
    filename: str,
    text: str,
    style: str | None = None,
    font_name: str | None = None,
    font_size: float | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    color: str | None = None,
) -> str:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    marks, applied = new_text_marks(bold=bold, italic=italic, color=color, font_size=font_size, font_name=font_name)
    blocks, label = styled_blocks(text, style, marks)
    extra: dict[str, Any] = {"text": _preview(text)}
    if label:
        extra["style"] = label
    if applied:
        extra["formatting"] = applied
    return await _place(filename, lambda _view: blocks, "Paragraph added successfully", **extra)


@tool_errors
async def add_list(
    filename: str,
    items: list[Any],
    list_type: str = "bullet",
    checked_items: list[int] | None = None,
    target_text: str | None = None,
    target_paragraph_index: int | None = None,
    position: str = "after",
) -> str:
    kind = PB.resolve_list_kind(list_type)
    parsed = PB.parse_list_items(items)
    if checked_items is not None:
        if kind != "checklist":
            raise ValueError("checked_items only applies to list_type='checklist'")
        for number in checked_items:
            if isinstance(number, bool) or not isinstance(number, int) or not (0 <= number < len(parsed)):
                raise ValueError(
                    f"checked_items contains {number!r}; item numbers are 0-{len(parsed) - 1} (0 = first item)"
                )
        parsed = [(text, checked or index in checked_items) for index, (text, checked) in enumerate(parsed)]
    elif kind != "checklist" and any(checked for _text, checked in parsed):
        raise ValueError("Only a checklist has ticked items; use list_type='checklist'")
    node = PB.list_node(kind, parsed)
    listed = [{"text": _preview(text, 80), **({"checked": checked} if kind == "checklist" else {})} for text, checked in parsed]
    return await _place(
        filename, lambda _view: [node], f"{kind.capitalize()} list with {len(parsed)} item(s) added",
        target_text, target_paragraph_index, position,
        list_type=kind, node_type=node["type"], item_count=len(parsed), items=listed,
    )


@tool_errors
async def add_table(filename: str, rows: int, cols: int, data: list[list[Any]] | None = None) -> str:
    node = PB.table(rows, cols, data)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        PB.append_blocks(view, [node])
        saved = await save_document(api, view)
        tables = view.tables()
        table_index = next((i for i, ref in enumerate(tables) if ref.node is node), None)
        first = index_of(view, node)
    return ok(
        f"Table ({rows}x{cols}) added successfully",
        **changed_blocks(view, saved),
        paragraph_index=first,
        table_index=table_index,
        rows=rows,
        columns=cols,
        header_row=True,
    )


@tool_errors
async def add_page_break(filename: str) -> str:
    """Start a new page: the editor stores each page as its own page block."""
    async with BackendAPI() as api:
        document, view = await open_document(api, filename)
        last = view.pages[-1]
        if last.block_id is None:
            # a document that was never written to: its first page is created by the first save
            created = await api.create_page_block(document["id"], 0, last.serialize())
            last.block = created
            last.block_id = created["id"]
        next_index = max((page.block.get("block_index") or 0) for page in view.pages) + 1
        new_page = S.dumps({"type": "doc", "content": [S.new_paragraph()]})
        block = await api.create_page_block(document["id"], next_index, new_page)
    return ok(
        "Page break added: a new page was started",
        document_id=document["id"],
        document_name=document.get("title"),
        new_page_block_id=block["id"],
        page_number=block.get("page_number"),
        page_count=len(view.pages) + 1,
    )


# ---------------------------------------------------------------------------
# delete / replace
# ---------------------------------------------------------------------------

@tool_errors
async def delete_paragraph(filename: str, paragraph_index: int) -> str:
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        ref = view.top_ref(paragraph_index)
        removed = {"type": ref.type, "text": _preview(R.block_text(ref.node))}
        del ref.container[ref.index]
        saved = await save_document(api, view)
    return ok(
        f"Paragraph at index {paragraph_index} deleted successfully",
        **changed_blocks(view, saved),
        deleted=removed,
        block_count=view.top_count(),
    )


@tool_errors
async def search_and_replace(filename: str, find_text: str, replace_text: str) -> str:
    if not isinstance(find_text, str) or find_text == "":
        raise ValueError("find_text must not be empty")
    if not isinstance(replace_text, str):
        raise ValueError("replace_text must be a string (an empty string deletes the found text)")
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        matches = view.find_occurrences(find_text, match_case=True)
        hint = "" if matches else not_found_hint(view, find_text, match_case=True)
        replaced, mixed = replace_matches(matches, replace_text)
        saved = await save_document(api, view)
    count = len(matches)
    message = (
        f"Replaced {count} occurrence(s) of '{find_text}' with '{replace_text}'" if count else
        f"'{find_text}' was not found (matching is case-sensitive and within one paragraph); nothing was changed."
        f"{hint} replace_text offers case-insensitive and whole-word matching."
    )
    extra: dict[str, Any] = {}
    if not count and hint:
        extra["hint"] = hint.strip()
    if mixed:
        extra["mixed_formatting_replacements"] = mixed
        extra["note"] = MIXED_FORMAT_NOTE.format(n=mixed)
    return ok(message, **changed_blocks(view, saved), replacements=count, **extra)


@tool_errors
async def replace_paragraph_block_below_header(filename: str, header_text: str, new_paragraphs: list[Any]) -> str:
    if not isinstance(header_text, str) or not header_text.strip():
        raise ValueError("header_text must be text of the heading whose section is replaced")
    if not isinstance(new_paragraphs, list):
        raise ValueError("new_paragraphs must be a list of paragraph texts")
    new_blocks: list[dict[str, Any]] = []
    for position, entry in enumerate(new_paragraphs):
        if isinstance(entry, dict):
            text, style = entry.get("text", ""), entry.get("style")
        else:
            text, style = entry, None
        if not isinstance(text, (str, int, float)) or isinstance(text, bool):
            raise ValueError(f"new_paragraphs[{position}] must be a paragraph text or {{'text': ..., 'style': ...}}")
        new_blocks.extend(styled_blocks(str(text), style, [])[0])
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename, create_page=False)
        tops = view.top_level()
        wanted = header_text.strip().lower()
        header = next((r for r in tops if r.type == "heading" and wanted in T.visible_text(r.node).lower()), None)
        if header is None:
            titles = [T.visible_text(r.node) for r in tops if r.type == "heading"]
            raise ValueError(
                f"Header {header_text!r} not found. Headings in this document: "
                + (", ".join(repr(t) for t in titles[:20]) if titles else "none")
            )
        # everything up to the next heading goes, also when the section runs on to the next page
        doomed = []
        for ref in tops[header.top_index + 1:]:
            if ref.type == "heading":
                break
            doomed.append(ref)
        for ref in reversed(doomed):
            for index, node in enumerate(ref.container):
                if node is ref.node:
                    del ref.container[index]
                    break
        at = next(i for i, node in enumerate(header.container) if node is header.node) + 1
        header.container[at:at] = new_blocks
        saved = await save_document(api, view)
    return ok(
        f"Replaced {len(doomed)} node(s) below '{T.visible_text(header.node)}' with {len(new_blocks)} new paragraph(s)",
        **changed_blocks(view, saved),
        header=T.visible_text(header.node),
        deleted_count=len(doomed),
        created_count=len(new_blocks),
    )


# ---------------------------------------------------------------------------
# insert_*_near_text
# ---------------------------------------------------------------------------

@tool_errors
async def insert_header_near_text(
    filename: str,
    target_text: str | None = None,
    header_title: str = "",
    position: str = "after",
    header_style: str = "Heading 1",
    target_paragraph_index: int | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    font_name: str | None = None,
    font_size: float | None = None,
) -> str:
    level = validate_header_style(header_style)
    if not isinstance(header_title, str) or not header_title.strip():
        raise ValueError("header_title must not be empty")
    marks, applied = new_text_marks(bold=bold, italic=italic, font_size=font_size, font_name=font_name)
    extra: dict[str, Any] = {"level": level, "bold_mark": bool(applied.get("bold"))}
    if applied:
        extra["formatting"] = applied
    if not applied.get("bold"):
        extra["note"] = HEADING_BOLD_NOTE
    return await _place(
        filename, lambda _view: [PB.heading(header_title, level, marks)], f"Header '{header_title}' inserted successfully",
        target_text, target_paragraph_index, position, **extra,
    )


@tool_errors
async def insert_numbered_list_near_text(
    filename: str,
    target_text: str | None = None,
    list_items: list[Any] | None = None,
    position: str = "after",
    target_paragraph_index: int | None = None,
    bullet_type: str = "bullet",
) -> str:
    kind = PB.resolve_list_kind(bullet_type, "bullet_type")
    parsed = PB.parse_list_items(list_items, "list_items")
    if kind != "checklist" and any(checked for _text, checked in parsed):
        raise ValueError("Only a checklist has ticked items; use bullet_type='checklist'")
    node = PB.list_node(kind, parsed)
    return await _place(
        filename, lambda _view: [node], f"List with {len(parsed)} items inserted successfully",
        target_text, target_paragraph_index, position,
        list_type=kind, node_type=node["type"], item_count=len(parsed),
    )


@tool_errors
async def insert_line_or_paragraph_near_text(
    filename: str,
    target_text: str | None = None,
    line_text: str = "",
    position: str = "after",
    line_style: str | None = None,
    target_paragraph_index: int | None = None,
) -> str:
    if not isinstance(line_text, str):
        raise ValueError("line_text must be a string")
    blocks, label = styled_blocks(line_text, line_style, [])
    extra = {"style": label} if label else {}
    return await _place(
        filename, lambda _view: blocks, "Paragraph inserted successfully",
        target_text, target_paragraph_index, position, **extra,
    )
