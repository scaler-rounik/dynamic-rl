"""Paragraph-level formatting (Home ribbon, Paragraph and Styles groups).

Each tool changes the attributes the corresponding editor command changes and saves the page
with ``PATCH /api/blocks/{id}``:

* alignment        ``setTextAlign``            -> ``attrs.textAlign`` (paragraphs and headings)
* shading          ``setParagraphBackground``  -> ``attrs.backgroundColor`` (paragraphs and headings)
* line spacing     ``setLineHeight`` / ``updateAttributes('paragraph', {spacingBefore|After})``
* borders          ``setParagraphBorder``      -> ``borderTop/Bottom/Left/Right`` + width/style/colour/padding
* styles           ``setNode`` / ``setHeading`` / ``setBlockquote`` / ``setMark('characterStyle')``
* line numbers     ``toggleSuppressLineNumber``-> ``attrs.suppressLineNumber``
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import NodeRef
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)


def _preview(ref: NodeRef) -> dict[str, Any]:
    text = T.visible_text(ref.node)
    return {
        "paragraph_index": ref.top_index,
        "block_type": ref.type,
        "text": text if len(text) <= 80 else text[:77] + "...",
    }


def _only_paragraphs(refs: list[NodeRef], what: str) -> list[NodeRef]:
    paragraphs = [ref for ref in refs if ref.type == "paragraph"]
    if not paragraphs:
        kinds = ", ".join(sorted({ref.type for ref in refs}))
        raise ValueError(
            f"{what} can only be set on paragraphs; the selected block is a {kinds}. "
            "(The editor stores this setting on paragraph nodes only.)"
        )
    return paragraphs


@tool_errors
async def set_paragraph_alignment(
    filename: str,
    alignment: str,
    paragraph_index: int | None = None,
    target_text: str | None = None,
) -> str:
    key = (alignment or "").strip().lower()
    if key not in ui.ALIGNMENTS:
        raise ValueError(f"alignment={alignment!r} must be one of: left, center, right, justify")
    value = ui.ALIGNMENTS[key]
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        refs = [r for r in view.select_textblocks(paragraph_index, target_text) if r.type in ("paragraph", "heading")]
        if not refs:
            raise ValueError("The selected block has no paragraph or heading to align")
        for ref in refs:
            S.ensure_attrs(ref.node)["textAlign"] = value
        saved = await save_document(api, view)
    return ok(f"Alignment set to {value} on {len(refs)} block(s)", **changed_blocks(view, saved),
              alignment=value, blocks=[_preview(r) for r in refs])


@tool_errors
async def set_paragraph_shading(
    filename: str,
    color: str,
    paragraph_index: int | None = None,
    target_text: str | None = None,
) -> str:
    value = None if ui.is_no_color(color) else ui.normalize_text_color(color, "color")
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        refs = [r for r in view.select_textblocks(paragraph_index, target_text) if r.type in ("paragraph", "heading")]
        if not refs:
            raise ValueError("The selected block has no paragraph or heading to shade")
        for ref in refs:
            S.ensure_attrs(ref.node)["backgroundColor"] = value
        saved = await save_document(api, view)
    message = f"Shading {value} applied to {len(refs)} block(s)" if value else f"Shading removed from {len(refs)} block(s)"
    return ok(message, **changed_blocks(view, saved), color=value, blocks=[_preview(r) for r in refs])


@tool_errors
async def set_line_spacing(
    filename: str,
    line_spacing: float | None = None,
    space_before_pt: float | None = None,
    space_after_pt: float | None = None,
    paragraph_index: int | None = None,
    target_text: str | None = None,
) -> str:
    if line_spacing is None and space_before_pt is None and space_after_pt is None:
        raise ValueError("Pass at least one of line_spacing, space_before_pt, space_after_pt")
    changes: dict[str, Any] = {}
    if line_spacing is not None:
        number = float(line_spacing)
        if not (1 <= number <= 132):
            raise ValueError(
                f"line_spacing={ui.js_number_str(number)} is out of range; use 1-132 "
                "(presets: 1, 1.15, 1.5, 2, 2.5, 3)"
            )
        changes["lineHeight"] = ui.js_number_str(number)  # setLineHeight(spacing.toString())
    for argument, value, attr in (
        ("space_before_pt", space_before_pt, "spacingBefore"),
        ("space_after_pt", space_after_pt, "spacingAfter"),
    ):
        if value is None:
            continue
        number = float(value)
        if not (0 <= number <= 1584):
            raise ValueError(f"{argument}={ui.js_number_str(number)} is out of range; use 0-1584 points")
        changes[attr] = ui.json_number(number)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        refs = _only_paragraphs(view.select_textblocks(paragraph_index, target_text), "Line spacing")
        for ref in refs:
            S.ensure_attrs(ref.node).update(changes)
        saved = await save_document(api, view)
    return ok(f"Spacing updated on {len(refs)} paragraph(s)", **changed_blocks(view, saved),
              changed=changes, blocks=[_preview(r) for r in refs])


@tool_errors
async def set_paragraph_borders(
    filename: str,
    position: str,
    weight_pt: float | None = None,
    line_style: str | None = None,
    color: str | None = None,
    padding_pt: float | None = None,
    paragraph_index: int | None = None,
    target_text: str | None = None,
) -> str:
    key = (position or "").strip().lower()
    if key not in ui.PARAGRAPH_BORDER_POSITIONS:
        raise ValueError(
            f"position={position!r} is not supported. Use one of: outside, all, top, bottom, left, right, none, "
            "inside, inside vertical, inside horizontal."
        )
    pos = ui.PARAGRAPH_BORDER_POSITIONS[key]
    changes: dict[str, Any] = {}
    if weight_pt is not None:
        number = float(weight_pt)
        if number not in ui.BORDER_WEIGHTS_PT:
            raise ValueError(
                f"weight_pt={ui.js_number_str(number)} is not offered. Border weights (pt): "
                + ", ".join(ui.js_number_str(w) for w in ui.BORDER_WEIGHTS_PT)
            )
        changes["borderWidth"] = ui.json_number(number)
    if line_style is not None:
        style = line_style.strip().lower()
        if style not in ui.PARAGRAPH_BORDER_STYLES:
            raise ValueError(f"line_style={line_style!r} is not offered. Use: {', '.join(ui.PARAGRAPH_BORDER_STYLES)}.")
        changes["borderStyle"] = style
    if color is not None:
        changes["borderColor"] = ui.normalize_text_color(color, "color")
    if padding_pt is not None:
        number = float(padding_pt)
        if number not in ui.PARAGRAPH_BORDER_PADDINGS_PT:
            raise ValueError(f"padding_pt={ui.js_number_str(number)} is not offered. Use a whole number 0-10.")
        changes["borderPadding"] = ui.json_number(number)
    sides = {"top": "borderTop", "bottom": "borderBottom", "left": "borderLeft", "right": "borderRight"}
    if pos in ("all", "outside"):
        changes.update({attr: True for attr in sides.values()})
    elif pos in sides:
        changes.update({attr: side == pos for side, attr in sides.items()})
    elif pos == "none":
        changes.update({attr: False for attr in sides.values()})
    note = None
    if pos in ("inside", "insideVertical", "insideHorizontal"):
        note = (
            "Inside border positions do not change which sides of a paragraph are bordered in this editor "
            "(only weight/style/colour/padding, if given, were applied)."
        )
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        refs = _only_paragraphs(view.select_textblocks(paragraph_index, target_text), "Paragraph borders")
        for ref in refs:
            S.ensure_attrs(ref.node).update(changes)
        saved = await save_document(api, view)
    extra = {"note": note} if note else {}
    return ok(f"Borders ({pos}) applied to {len(refs)} paragraph(s)", **changed_blocks(view, saved),
              changed=changes, blocks=[_preview(r) for r in refs], **extra)


@tool_errors
async def set_line_number_suppression(
    filename: str,
    suppress: bool = True,
    paragraph_index: int | None = None,
    target_text: str | None = None,
) -> str:
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        refs = [r for r in view.select_textblocks(paragraph_index, target_text) if r.type in ("paragraph", "heading")]
        if not refs:
            raise ValueError("The selected block has no paragraph or heading")
        for ref in refs:
            S.ensure_attrs(ref.node)["suppressLineNumber"] = bool(suppress)
        saved = await save_document(api, view)
    state = "suppressed" if suppress else "shown"
    return ok(f"Line numbers {state} for {len(refs)} block(s)", **changed_blocks(view, saved),
              suppress=bool(suppress), blocks=[_preview(r) for r in refs])


# ---------------------------------------------------------------------------
# styles
# ---------------------------------------------------------------------------

def _require_direct_block(ref: NodeRef, style_label: str) -> None:
    """Heading / paragraph / quote styles change the block type; inside a list item the editor
    would first pull the paragraph out of its list, which this tool does not do."""
    if ref.parent is not None and ref.parent.type in S.ITEM_TYPES:
        raise ValueError(
            f"The paragraph is inside a list item. Applying '{style_label}' there makes the editor take it out "
            "of the list first; remove the list formatting with convert_to_list(list_type='none') and retry."
        )


def _set_paragraph_style(ref: NodeRef, style_name: str) -> None:
    """``setNode('paragraph', {styleName})`` - keeps attributes both node types share."""
    node = ref.node
    if node.get("type") == "paragraph":
        S.ensure_attrs(node)["styleName"] = style_name
        return
    carried = {k: v for k, v in (node.get("attrs") or {}).items() if k in S.SHARED_TEXTBLOCK_ATTRS}
    node["type"] = "paragraph"
    node["attrs"] = S.with_defaults("paragraph", carried, styleName=style_name)


def _set_heading(ref: NodeRef, level: int) -> None:
    """``setHeading({level})`` = ``setNode('heading', {level})``."""
    node = ref.node
    carried = {k: v for k, v in (node.get("attrs") or {}).items() if k in S.SHARED_TEXTBLOCK_ATTRS}
    node["type"] = "heading"
    node["attrs"] = S.with_defaults("heading", carried, level=level)


@tool_errors
async def apply_text_style(
    filename: str,
    style: str,
    paragraph_index: int | None = None,
    target_text: str | None = None,
    occurrence_index: int | None = None,
) -> str:
    label, kind, value = ui.resolve_text_style(style)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        affected: list[dict[str, Any]] = []
        if kind == "character":
            # Character styles go on the selected text itself.
            from .text_format_tools import select_ranges

            ranges, _found = select_ranges(view, target_text, paragraph_index, occurrence_index, True)
            mark = {"type": "characterStyle", "attrs": {"charStyle": value}}
            for ref, start, end in ranges:
                affected.append({**_preview(ref), "styled_text": T.visible_text(ref.node)[start:end]})
                T.update_marks(ref.node, start, end, lambda marks: S.add_mark(marks, mark))
        else:
            refs = [r for r in view.select_textblocks(paragraph_index, target_text) if r.type in ("paragraph", "heading")]
            if not refs:
                raise ValueError("The selected block has no paragraph or heading to style")
            for ref in refs:
                if kind == "paragraph":
                    if ref.type == "heading":
                        _require_direct_block(ref, label)
                    _set_paragraph_style(ref, value)
                    if value in ("normal", "no-spacing"):
                        # Normal / No Spacing also clear character styles (unsetMark('characterStyle'))
                        length = len(T.visible_text(ref.node))
                        if length:
                            T.update_marks(ref.node, 0, length, lambda marks: S.remove_mark(marks, "characterStyle"))
                elif kind == "heading":
                    if ref.type != "heading":
                        _require_direct_block(ref, label)
                    _set_heading(ref, value)
                elif kind == "quote":
                    _require_direct_block(ref, label)
                    if ref.closest({"blockquote"}) is not None:
                        raise ValueError("The paragraph already is a quote")
                    ref.container[ref.index] = {
                        "type": "blockquote",
                        "attrs": S.with_defaults("blockquote"),
                        "content": [ref.node],
                    }
                affected.append(_preview(ref))
        saved = await save_document(api, view)
    return ok(f"Style '{label}' applied to {len(affected)} block(s)", **changed_blocks(view, saved),
              style=label, style_kind=kind, blocks=affected)
