"""Read tools for discovering what the editing tools address.

* ``get_document_structure`` - every top-level block with its ``paragraph_index``, type, text
  and (for lists / tables) the nested items, i.e. the numbering the editing tools take.  With
  ``include_formatting`` a block whose parts are formatted differently also lists its ``runs``
  (each stretch of text with its own marks), so a struck or bold passage can be told from the
  text around it.  Blocks with an active comment beside them carry its id.
* ``get_paragraph_formatting`` - the stored TipTap JSON of one block (marks and attributes),
  to check formatting before or after an edit; ``compact`` gives the same block as text runs,
  marks and non-default attributes only (a table's stored JSON runs to 100,000 characters, an
  embedded picture's to 400,000: compact shortens its data URI to type and size).
* ``list_editor_options`` - the fixed choices the editor's ribbons offer (fonts, colours,
  table styles, symbols, list styles, text styles, page presets).
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters import pm_schema as S
from ..adapters import pm_tables as PT
from ..adapters import pm_text as T
from ..adapters import ui_catalog as ui
from ..adapters import ui_catalog_data as data
from ..adapters.doc_session import describe, ok, open_document, tool_errors
from ..adapters.pm_blocks import NodeRef
from ..client.backend_api import BackendAPI
from .comment_admin_tools import active_thread_blocks

logger = logging.getLogger(__name__)

_PREVIEW = 160


def _clip(text: str, limit: int | None = _PREVIEW) -> str:
    return text if limit is None or len(text) <= limit else text[: limit - 3] + "..."


def _mark_summary(block: dict[str, Any]) -> list[str]:
    """Distinct mark types (with their key attribute) used anywhere in a textblock."""
    seen: list[str] = []
    for child in block.get("content") or []:
        for mark in child.get("marks") or []:
            attrs = mark.get("attrs") or {}
            if mark.get("type") == "textStyle":
                for key in ("color", "fontFamily", "fontSize"):
                    if attrs.get(key):
                        label = f"{key}={attrs[key]}"
                        if label not in seen:
                            seen.append(label)
                continue
            label = mark.get("type", "")
            if mark.get("type") == "highlight" and attrs.get("color"):
                label = f"highlight={attrs['color']}"
            elif mark.get("type") == "characterStyle" and attrs.get("charStyle"):
                label = f"characterStyle={attrs['charStyle']}"
            elif mark.get("type") == "bookmark" and attrs.get("name"):
                label = f"bookmark={attrs['name']}"
            elif mark.get("type") == "link" and attrs.get("href"):
                label = f"link={attrs['href']}"
            if label and label not in seen:
                seen.append(label)
    return seen


def _changed_attrs(node: dict[str, Any], skip: tuple[str, ...] = ()) -> dict[str, Any]:
    """The attributes of *node* that differ from the schema's defaults."""
    attrs = node.get("attrs") or {}
    defaults = S.NODE_DEFAULTS.get(node.get("type", ""), {})
    return {
        key: value for key, value in attrs.items()
        if key not in skip and (key not in defaults or defaults[key] != value) and value is not None
    }


def _runs(block: dict[str, Any], limit: int | None = None) -> list[dict[str, Any]]:
    """Each stretch of text of a textblock with its own marks - only when they differ.

    A block formatted uniformly returns ``[]``: its ``marks`` already say everything.
    """
    children = [child for child in block.get("content") or [] if S.is_text(child) and child.get("text")]
    if len({S.marks_key(child.get("marks")) for child in children}) < 2:
        return []
    return [
        {"text": _clip(child.get("text", ""), limit), "marks": _mark_summary({"content": [child]})}
        for child in children
    ]


def _block_formatting(block: dict[str, Any], run_limit: int | None = None) -> dict[str, Any]:
    """Non-default paragraph-level attributes, the marks in use and - where parts of the
    block are formatted differently - the runs."""
    changed = _changed_attrs(block, skip=("level",))
    out: dict[str, Any] = {}
    if changed:
        out["attrs"] = changed
    marks = _mark_summary(block)
    if marks:
        out["marks"] = marks
    runs = _runs(block, run_limit)
    if runs:
        out["runs"] = runs
    previews = [
        {"text": (child.get("attrs") or {}).get("displayText") or (child.get("attrs") or {}).get("url") or "",
         "url": (child.get("attrs") or {}).get("url")}
        for child in block.get("content") or [] if child.get("type") == "inlineLinkPreview"
    ]
    if previews:
        out["link_previews"] = previews
    return out


def _item_formatting(item: dict[str, Any], run_limit: int | None = None) -> dict[str, Any]:
    """Marks (and differing runs) of the paragraphs of one list item."""
    marks: list[str] = []
    runs: list[dict[str, Any]] = []
    for child in item.get("content") or []:
        if S.is_textblock(child):
            for label in _mark_summary(child):
                if label not in marks:
                    marks.append(label)
            runs.extend(_runs(child, run_limit))
    out: dict[str, Any] = {}
    if marks:
        out["marks"] = marks
    if runs:
        out["runs"] = runs
    return out


def _compact_cell(cell: dict[str, Any]) -> dict[str, Any]:
    """A table cell in the compact form: its text (with marks / runs) when it holds one
    paragraph, otherwise its blocks; ``header`` for a header cell, ``attrs`` for its own
    non-default attributes (shading, spans, borders), ``paragraph_attrs`` for its paragraph's."""
    entry: dict[str, Any] = {}
    if cell.get("type") == "tableHeader":
        entry["header"] = True
    changed = _changed_attrs(cell)
    if changed:
        entry["attrs"] = changed
    blocks = [child for child in cell.get("content") or [] if isinstance(child, dict)]
    if len(blocks) == 1 and blocks[0].get("type") == "paragraph":
        paragraph = blocks[0]
        entry["text"] = T.visible_text(paragraph)
        formatting = _block_formatting(paragraph)
        if "attrs" in formatting:
            formatting["paragraph_attrs"] = formatting.pop("attrs")
        entry.update(formatting)
        atoms = [child.get("type") for child in paragraph.get("content") or [] if not S.is_text(child)]
        if atoms:
            entry["inline_nodes"] = atoms
    else:
        entry["blocks"] = [compact_node(child) for child in blocks]
    return entry


def compact_node(node: dict[str, Any]) -> dict[str, Any]:
    """One block without what the schema fills in by itself.

    A paragraph or heading becomes its text, its non-default attributes, its marks and - where
    parts are formatted differently - its runs; a table becomes its rows, each a list of cells
    in that form (see :func:`_compact_cell`); any other node keeps its type, non-default
    attributes and its children in the same form.  Nothing a caller set is left out.
    """
    node_type = node.get("type", "")
    entry: dict[str, Any] = {"type": node_type}
    if node_type == "table":
        changed = _changed_attrs(node)
        if changed:
            entry["attrs"] = changed
        entry["rows"] = [
            [_compact_cell(cell) for cell in PT.cells_of(row)] for row in PT.rows_of(node)
        ]
        return entry
    if S.is_textblock(node):
        if node_type == "heading":
            entry["level"] = (node.get("attrs") or {}).get("level")
        entry["text"] = T.visible_text(node)
        entry.update(_block_formatting(node))
        atoms = [child.get("type") for child in node.get("content") or [] if not S.is_text(child)]
        if atoms:
            entry["inline_nodes"] = atoms
        return entry
    changed = _changed_attrs(node)
    if "src" in changed:
        changed["src"] = R.short_src(changed["src"])
    if changed:
        entry["attrs"] = changed
    children = node.get("content")
    if isinstance(children, list) and children:
        entry["content"] = [compact_node(child) for child in children if isinstance(child, dict)]
    return entry


def _describe_block(ref: NodeRef, table_counter: list[int], include_formatting: bool, full_text: bool = False) -> dict[str, Any]:
    node = ref.node

    def limit(clipped: int) -> int | None:
        return None if full_text else clipped

    node_type = ref.type
    entry: dict[str, Any] = {
        "paragraph_index": ref.top_index,
        "page": ref.page.page_index + 1,
        "type": node_type,
    }
    if S.is_textblock(node):
        entry["text"] = _clip(T.visible_text(node), limit(_PREVIEW))
        if node_type == "heading":
            entry["level"] = (node.get("attrs") or {}).get("level")
        style = (node.get("attrs") or {}).get("styleName")
        if style:
            entry["style"] = style
        if include_formatting:
            entry.update(_block_formatting(node, limit(80)))
    elif node_type in S.LIST_TYPES:
        items = []
        for item in node.get("content") or []:
            item_entry: dict[str, Any] = {"text": _clip(S.node_text(item), limit(100))}
            if item.get("type") == "taskItem":
                item_entry["checked"] = bool((item.get("attrs") or {}).get("checked"))
            if include_formatting:
                item_entry.update(_item_formatting(item, limit(80)))
            items.append(item_entry)
        entry["items"] = items
        if include_formatting and node.get("attrs"):
            entry["attrs"] = node["attrs"]
    elif node_type == "table":
        rows, cols = PT.dimensions(node)
        entry["table_index"] = table_counter[0]
        table_counter[0] += 1
        entry["rows"] = rows
        entry["columns"] = cols
        first_row = PT.rows_of(node)[:1]
        entry["first_row"] = [_clip(S.node_text(cell), limit(40)) for row in first_row for cell in PT.cells_of(row)]
        entry["style"] = (node.get("attrs") or {}).get("data-table-style")
    elif node_type == "image":
        entry["src"] = R.short_src((node.get("attrs") or {}).get("src"))
    elif node_type == "blockquote":
        entry["text"] = _clip(S.node_text(node), limit(_PREVIEW))
    else:
        text = S.node_text(node)
        if text:
            entry["text"] = _clip(text, limit(_PREVIEW))
    return entry


@tool_errors
async def get_document_structure(filename: str, include_formatting: bool = False, full_text: bool = False) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        table_counter = [0]
        blocks = [_describe_block(ref, table_counter, include_formatting, full_text) for ref in view.top_level()]
        # the comments the page shows beside the text (active threads): which block each is on
        thread_ids, by_block = await active_thread_blocks(api, document, view)
    for entry in blocks:
        ids = by_block.get(entry["paragraph_index"])
        if ids:
            entry["open_comment_ids"] = ids
    return ok(
        f"{len(blocks)} top-level block(s) on {len(view.pages)} page(s)",
        **describe(document),
        page_count=len(view.pages),
        block_count=len(blocks),
        table_count=table_counter[0],
        open_comment_threads=len(thread_ids),
        text_clipped=not full_text,
        blocks=blocks,
    )


_LARGE_NODE = 20_000  # characters of stored JSON above which the result points at compact=true


@tool_errors
async def get_paragraph_formatting(filename: str, paragraph_index: int, compact: bool = False) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        ref = view.top_ref(paragraph_index)
    common: dict[str, Any] = {
        **describe(document),
        "paragraph_index": paragraph_index,
        "page": ref.page.page_index + 1,
        "block_id": ref.page.block_id,
        "type": ref.type,
        "text": _clip(S.node_text(ref.node), 400),
    }
    if compact:
        return ok(
            f"Block {paragraph_index} is a {ref.type} (compact form: text runs, marks and non-default attributes)",
            **common,
            compact=True,
            block=compact_node(ref.node),
        )
    extra: dict[str, Any] = {}
    stored = len(S.dumps(ref.node))
    if stored > _LARGE_NODE:
        extra["note"] = (
            f"The stored JSON of this {ref.type} is {stored} characters. compact=true returns the same block as "
            "text runs, marks and non-default attributes only."
        )
    return ok(f"Block {paragraph_index} is a {ref.type}", **common, node=ref.node, **extra)


# ---------------------------------------------------------------------------
# catalogs
# ---------------------------------------------------------------------------

def _catalog(option_type: str) -> tuple[str, Any]:
    key = (option_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key in ("fonts", "font", "font_family", "font_families"):
        return "fonts", {
            "ms_word_fonts": list(data.MS_WORD_FONTS),
            "google_fonts": sorted(data.GOOGLE_FONTS, key=str.lower),
            "note": "Pass the font name; the tool stores the same font-family chain the Font dropdown stores.",
        }
    if key in ("font_sizes", "font_size", "sizes"):
        return "font_sizes", {"presets_pt": ui.FONT_SIZE_PRESETS, "custom": "any size from 1 to 400 pt"}
    if key in ("theme_colors", "theme_colours"):
        return "theme_colors", [{"name": label, "color": colour} for label, colour in data.THEME_COLORS]
    if key in ("standard_colors", "standard_colours", "colors", "colours"):
        return "standard_colors", [{"name": label, "color": colour} for label, colour in data.STANDARD_COLORS]
    if key in ("highlight_colors", "highlight_colours", "highlight"):
        return "highlight_colors", [{"name": label, "color": colour} for label, colour in data.HIGHLIGHT_COLORS]
    if key in ("cell_shading_colors", "cell_shading", "shading_colors"):
        return "cell_shading_colors", list(data.CELL_SHADING_COLORS)
    if key in ("table_styles", "table_style"):
        return "table_styles", {
            "styles": [{"id": entry["id"], "name": entry["name"]} for entry in ui.TABLE_STYLES],
            "accent_colors": [{"name": label, "color": colour} for label, colour in data.TABLE_ACCENT_COLORS],
            "options": [argument for argument, _css in ui.TABLE_OPTION_CLASSES],
        }
    if key in ("symbols", "symbol"):
        return "symbols", {
            "quick_grid": list(data.DEFAULT_SYMBOLS),
            "all": [{"symbol": symbol, "name": name} for symbol, name in ui.all_symbols()],
        }
    if key in ("emojis", "emoji", "emoji_picker"):
        return "emojis", ui.emoji_catalog()
    if key in ("bullets", "bullet", "bullet_characters", "bullet_library"):
        return "bullets", [{"name": label, "char": char} for label, char in data.BULLET_LIBRARY]
    if key in ("numbering", "numbering_styles", "numbering_library"):
        return "numbering", {
            "library": [{"name": label, "numbering_type": t, "numbering_suffix": s} for label, t, s in data.NUMBERING_LIBRARY],
            "numbering_types": ui.NUMBERING_TYPES,
            "numbering_suffixes": ["period", "paren", "both-paren"],
        }
    if key in ("checklist_styles", "checklist", "checklists"):
        return "checklist_styles", [
            {"name": label, "checklist_style": style_id, "unchecked": char, "checked": checked}
            for label, style_id, char, checked in data.CHECKLIST_STYLES
        ]
    if key in ("text_styles", "styles", "style"):
        return "text_styles", [
            {"name": label, "kind": ui.TEXT_STYLES[label.lower()][0]} for label in ui.TEXT_STYLE_LABELS
        ]
    if key in ("page_sizes", "page_size"):
        return "page_sizes", {
            "presets": list(ui.PAGE_SIZE_PRESETS.values()),
            "custom": f"width_in / height_in between {ui.CUSTOM_PAGE_SIZE_MIN_IN:g} and {ui.CUSTOM_PAGE_SIZE_MAX_IN:g} inches",
        }
    if key in ("margin_presets", "margins"):
        return "margin_presets", list(ui.MARGIN_PRESETS.values())
    if key in ("borders", "border_options", "paragraph_borders", "page_borders"):
        return "borders", {
            "paragraph_border_positions": ["outside", "all", "top", "bottom", "left", "right", "none",
                                           "inside", "inside vertical", "inside horizontal"],
            "paragraph_border_weights_pt": ui.BORDER_WEIGHTS_PT,
            "paragraph_border_styles": ui.PARAGRAPH_BORDER_STYLES,
            "paragraph_border_padding_pt": ui.PARAGRAPH_BORDER_PADDINGS_PT,
            "page_border_placements": ["Box", "Top", "Bottom", "Left", "Right", "None"],
            "page_border_weights": ui.PAGE_BORDER_WEIGHTS,
            "page_border_line_styles": ui.PAGE_BORDER_LINE_STYLES,
        }
    raise ValueError(
        f"option_type={option_type!r} is not a catalog. Available: fonts, font_sizes, theme_colors, "
        "standard_colors, highlight_colors, cell_shading_colors, table_styles, symbols, emojis, bullets, numbering, "
        "checklist_styles, text_styles, page_sizes, margin_presets, borders."
    )


@tool_errors
async def list_editor_options(option_type: str) -> str:
    name, options = _catalog(option_type)
    return ok(f"Editor options: {name}", option_type=name, options=options)
