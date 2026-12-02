"""Character formatting on selected text (Home ribbon: B / I / U / S / x2 / x^2 / colour / highlight / font).

The ribbon buttons run TipTap mark commands on the selection and the page is then saved with
``PATCH /api/blocks/{id}``.  ``apply_text_formatting`` takes the selection as *text to find*
and writes the marks those commands produce:

=================  ==============================================  ===============================================
argument           editor command                                  stored on each selected text node
=================  ==============================================  ===============================================
bold               toggleBold                                      ``{"type": "bold"}``
italic             toggleItalic                                    ``{"type": "italic"}``
underline          toggleUnderline                                 ``{"type": "underline"}``
strikethrough      toggleStrike                                    ``{"type": "strike"}``
subscript          unsetSuperscript + toggleSubscript              ``{"type": "subscript"}``
superscript        unsetSubscript + toggleSuperscript              ``{"type": "superscript"}``
font_color         setColor / unsetColor                           ``textStyle.attrs.color``
highlight_color    toggleHighlight({color}) / unsetHighlight       ``{"type": "highlight", "attrs": {"color"}}``
font_family        setFontFamily(family with fallbacks)            ``textStyle.attrs.fontFamily``
font_size          setFontSize("<n>pt")                            ``textStyle.attrs.fontSize``
=================  ==============================================  ===============================================
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import NodeRef
from ..adapters.pm_search import not_found_hint
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

_SIMPLE_MARKS = {
    "bold": "bold",
    "italic": "italic",
    "underline": "underline",
    "strikethrough": "strike",
}


def build_mark_steps(
    *,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    strikethrough: bool | None = None,
    subscript: bool | None = None,
    superscript: bool | None = None,
    font_color: str | None = None,
    highlight_color: str | None = None,
    font_family: str | None = None,
    font_size: float | str | None = None,
) -> tuple[list[T.MarkFn], dict[str, Any]]:
    """Validate the formatting arguments; return mark transformers plus a summary of what is applied."""
    steps: list[T.MarkFn] = []
    applied: dict[str, Any] = {}

    for argument, value in (("bold", bold), ("italic", italic), ("underline", underline), ("strikethrough", strikethrough)):
        if value is None:
            continue
        mark_type = _SIMPLE_MARKS[argument]
        if value:
            steps.append(lambda marks, t=mark_type: S.add_mark(marks, {"type": t}))
        else:
            steps.append(lambda marks, t=mark_type: S.remove_mark(marks, t))
        applied[argument] = bool(value)

    if subscript and superscript:
        raise ValueError("Text cannot be both subscript and superscript; set only one of them to true")
    if subscript is not None:
        if subscript:
            steps.append(lambda marks: S.add_mark(S.remove_mark(marks, "superscript"), {"type": "subscript"}))
        else:
            steps.append(lambda marks: S.remove_mark(marks, "subscript"))
        applied["subscript"] = bool(subscript)
    if superscript is not None:
        if superscript:
            steps.append(lambda marks: S.add_mark(S.remove_mark(marks, "subscript"), {"type": "superscript"}))
        else:
            steps.append(lambda marks: S.remove_mark(marks, "superscript"))
        applied["superscript"] = bool(superscript)

    if font_color is not None:
        if ui.is_no_color(font_color):
            steps.append(lambda marks: S.unset_text_style(marks, "color"))
            applied["font_color"] = None
        else:
            colour = ui.normalize_text_color(font_color, "font_color")
            steps.append(lambda marks, c=colour: S.merge_text_style(marks, color=c))
            applied["font_color"] = colour

    if highlight_color is not None:
        if ui.is_no_color(highlight_color):
            steps.append(lambda marks: S.remove_mark(marks, "highlight"))
            applied["highlight_color"] = None
        else:
            colour = ui.normalize_highlight_color(highlight_color)
            steps.append(lambda marks, c=colour: S.add_mark(marks, {"type": "highlight", "attrs": {"color": c}}))
            applied["highlight_color"] = colour

    if font_family is not None:
        name, stored = ui.resolve_font_family(font_family)
        steps.append(lambda marks, f=stored: S.merge_text_style(marks, fontFamily=f))
        applied["font_family"] = stored
        applied["font_name"] = name

    if font_size is not None:
        stored_size = ui.normalize_font_size(font_size)
        steps.append(lambda marks, s=stored_size: S.merge_text_style(marks, fontSize=s))
        applied["font_size"] = stored_size

    if not steps:
        raise ValueError(
            "No formatting given. Set at least one of: bold, italic, underline, strikethrough, subscript, "
            "superscript, font_color, highlight_color, font_family, font_size."
        )
    return steps, applied


def select_ranges(
    view: Any,
    text: str | None,
    paragraph_index: int | None,
    occurrence_index: int | None,
    match_case: bool,
) -> tuple[list[tuple[NodeRef, int, int]], int]:
    """Resolve the 'selection' arguments to ``(textblock, start, end)`` ranges.

    Returns the ranges to format and the total number of occurrences found.
    """
    if text is None or text == "":
        if paragraph_index is None:
            raise ValueError(
                "Say what to format: pass text (the exact text to format) and/or paragraph_index "
                "(to format a whole block)."
            )
        blocks = [ref for ref in view.select_textblocks(paragraph_index=paragraph_index) if ref.type != "codeBlock"]
        ranges = [(ref, 0, len(T.visible_text(ref.node))) for ref in blocks if T.visible_text(ref.node)]
        if not ranges:
            raise ValueError(f"Block {paragraph_index} has no text to format")
        return ranges, len(ranges)

    matches = [m for m in view.find_occurrences(text, match_case=match_case, paragraph_index=paragraph_index) if m[0].type != "codeBlock"]
    if not matches:
        scope = f" in block {paragraph_index}" if paragraph_index is not None else ""
        hint = "" if not match_case else " (matching is case-sensitive; pass match_case=false to ignore case)"
        raise ValueError(
            f"text={text!r} was not found{scope}{hint}. Text is matched within one paragraph at a time; "
            "use find_text_in_document to check the wording."
            + not_found_hint(view, text, match_case=match_case, paragraph_index=paragraph_index)
        )
    if occurrence_index is None:
        return matches, len(matches)
    if isinstance(occurrence_index, bool) or not isinstance(occurrence_index, int) or not (0 <= occurrence_index < len(matches)):
        raise ValueError(
            f"occurrence_index={occurrence_index!r} is out of range: the text occurs {len(matches)} time(s) "
            f"(valid 0-{len(matches) - 1}; omit it to format every occurrence)"
        )
    return [matches[occurrence_index]], len(matches)


@tool_errors
async def apply_text_formatting(
    filename: str,
    text: str | None = None,
    paragraph_index: int | None = None,
    occurrence_index: int | None = None,
    match_case: bool = True,
    bold: bool | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    strikethrough: bool | None = None,
    subscript: bool | None = None,
    superscript: bool | None = None,
    font_color: str | None = None,
    highlight_color: str | None = None,
    font_family: str | None = None,
    font_size: float | str | None = None,
) -> str:
    steps, applied = build_mark_steps(
        bold=bold, italic=italic, underline=underline, strikethrough=strikethrough,
        subscript=subscript, superscript=superscript, font_color=font_color,
        highlight_color=highlight_color, font_family=font_family, font_size=font_size,
    )

    def transform(marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for step in steps:
            marks = step(marks)
        return marks

    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ranges, found = select_ranges(view, text, paragraph_index, occurrence_index, match_case)
        formatted = []
        for ref, start, end in ranges:
            formatted.append({
                "paragraph_index": ref.top_index,
                "block_type": ref.type,
                "text": T.visible_text(ref.node)[start:end],
            })
            T.update_marks(ref.node, start, end, transform)
        saved = await save_document(api, view)
    return ok(
        f"Formatted {len(ranges)} text range(s)",
        **changed_blocks(view, saved),
        applied=applied,
        occurrences_found=found,
        formatted_count=len(ranges),
        formatted=formatted[:50],
        changed=bool(saved),
    )
