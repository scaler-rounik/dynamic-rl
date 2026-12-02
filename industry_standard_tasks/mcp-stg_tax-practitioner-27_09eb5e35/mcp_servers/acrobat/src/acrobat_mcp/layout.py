"""Work with the backend's PDF layout analysis (``GET /api/files/{id}/layout``).

The Viewer's edit mode and its text-selection annotations are computed in the
browser from this layout response. The helpers here reproduce those computations
so a tool can store exactly the structure the frontend would have stored:

* ``default_edit_from_block``  - ``defaultEditFromMeta(blockMetasFromBackend(...))``
  from ``frontend/components/ESignMain/FilePreview.tsx`` + ``lib/edits/EditsContext.tsx``
* ``html_from_rich_runs``      - ``frontend/components/Viewer/pdfSceneHtml.ts``
* ``find_text_rects``          - what dragging a selection over text yields in
  ``frontend/components/Viewer/AnnotationLayer.tsx`` (one rect per text line,
  normalized 0..1 against the page).
"""

from __future__ import annotations

import math
import re
from typing import Any

from acrobat_mcp import fonts

_JS_WHITESPACE = (
    "\t\n\x0b\x0c\r \xa0          "
    "      　﻿"
)
_SAFE_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\Z")
_FONT_FAMILY_UNSAFE_RE = re.compile(r"[^A-Za-z0-9 ,_\-'\"]")


def js_round(value: float) -> int:
    """JavaScript ``Math.round`` (half rounds up), unlike Python's banker's rounding."""
    return math.floor(value + 0.5)


def _u16len(ch: str) -> int:
    """Length of one code point in UTF-16 code units (JS string indexing)."""
    return 2 if ord(ch) > 0xFFFF else 1


def u16_length(text: str) -> int:
    return sum(_u16len(ch) for ch in text)


def block_raw_text(block: dict[str, Any]) -> str:
    return "".join(str(span.get("text", "")) for span in block.get("spans", []))


def block_text(block: dict[str, Any]) -> str:
    """The block's text as the editor shows it (span texts joined, JS-trimmed)."""
    return block_raw_text(block).strip(_JS_WHITESPACE)


def pick_dominant_span(spans: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Longest span; ties keep the earliest (``pickDominantSpan``)."""
    if not spans:
        return None
    best = spans[0]
    best_len = u16_length(str(best.get("text", "")))
    for span in spans[1:]:
        length = u16_length(str(span.get("text", "")))
        if length > best_len:
            best, best_len = span, length
    return best


def block_char_styles(block: dict[str, Any]) -> dict[int, dict[str, bool]]:
    """offset -> {bold, italic} for every source glyph (``blockCharsFromBackendSpans``).

    Offsets are UTF-16 offsets into the trimmed block text. Glyphs with an empty
    box are skipped, exactly as in the frontend.
    """
    raw = block_raw_text(block)
    trim_start = u16_length(raw) - u16_length(raw.lstrip(_JS_WHITESPACE))
    trimmed_length = u16_length(raw.strip(_JS_WHITESPACE))
    styles: dict[int, dict[str, bool]] = {}
    raw_offset = 0
    for span in block.get("spans", []):
        span_chars = span.get("chars") or []
        glyph_index = 0
        for ch in str(span.get("text", "")):
            raw_char = None
            if ch not in "\n\r":
                raw_char = span_chars[glyph_index] if glyph_index < len(span_chars) else None
                glyph_index += 1
            offset = raw_offset - trim_start
            if raw_char and 0 <= offset < trimmed_length:
                x0, y0, x1, y1 = raw_char.get("bbox", (0, 0, 0, 0))
                if (x1 - x0) > 0 and (y1 - y0) > 0:
                    styles[offset] = {
                        "bold": bool(span.get("bold")),
                        "italic": bool(span.get("italic")),
                    }
            raw_offset += _u16len(ch)
    return styles


def default_edit_from_block(block: dict[str, Any]) -> dict[str, Any]:
    """The edit record the editor seeds when a block is first selected."""
    spans = block.get("spans", [])
    dominant = pick_dominant_span(spans) or {}
    display_name = fonts.clean_font_display_name(dominant.get("font")) or "Helvetica"
    hint = {"isSerif": bool(dominant.get("isSerif")), "isMono": bool(dominant.get("isMono"))}
    matched = fonts.preload_font_for(dominant.get("font") or display_name, hint)
    family_css = dominant.get("fontFamilyCss")
    if matched and family_css:
        base_chain = f"'{matched}', {family_css}"
    else:
        base_chain = family_css or fonts.build_font_family_chain(display_name, hint)
    xref = int(dominant.get("fontXref") or 0)
    fmt = str(dominant.get("fontFormat") or "").lower()
    if xref > 0 and fmt in {"ttf", "otf", "woff", "woff2"}:
        font_family = f"'pdf-font-{xref}', {base_chain}"
    else:
        font_family = base_chain

    raw_size = dominant.get("size")
    raw_size = float(raw_size) if raw_size is not None else 12.0
    size = max(8.0, min(160.0, js_round(raw_size * 10) / 10)) or 12.0

    line_height_pt = float(block.get("lineHeight") or 0)
    if line_height_pt > 0 and raw_size > 0:
        raw_line_height = min(3.0, max(1.0, line_height_pt / raw_size))
    else:
        raw_line_height = 1.2
    line_height = js_round(raw_line_height * 100) / 100

    edit: dict[str, Any] = {
        "font": display_name,
        "fontFamily": font_family,
        "size": size,
        "bold": bool(dominant.get("bold", False)),
        "italic": bool(dominant.get("italic", False)),
        "underline": False,
        "color": dominant.get("color") or "#000000",
        "align": block.get("align") or "left",
        "lineHeight": line_height,
        "paragraphSpacing": 0,
        "horizontalScale": 100,
        "tracking": 0,
        "content": block_text(block),
    }
    if block.get("contentHtml"):
        edit["contentHtml"] = block["contentHtml"]
    return edit


def _escape_html(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _wrap_run(html: str, style: dict[str, Any]) -> str:
    out = html
    if style.get("bold"):
        out = f"<b>{out}</b>"
    if style.get("italic"):
        out = f"<i>{out}</i>"
    if style.get("underline"):
        out = f"<u>{out}</u>"
    decls: list[str] = []
    size = style.get("size")
    if size is not None and math.isfinite(size) and size > 0:
        shown = int(size) if float(size).is_integer() else size
        decls.append(f"font-size: {shown}pt")
    color = style.get("color")
    if color is not None and _SAFE_COLOR_RE.match(color):
        decls.append(f"color: {color}")
    family = style.get("fontFamily")
    if family is not None:
        safe = _FONT_FAMILY_UNSAFE_RE.sub("", family).strip()
        if safe:
            escaped = safe.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
            decls.append(f"font-family: {escaped}")
    if decls:
        out = f'<span style="{"; ".join(decls)}">{out}</span>'
    return out


def html_from_rich_runs(
    text: str,
    char_styles: dict[int, dict[str, bool]],
    runs: list[dict[str, Any]] | None = None,
) -> str:
    """Serialize block text + per-range runs to the HTML the editor saves."""
    runs = runs or []
    if not char_styles and not runs:
        return "<br/>".join(_escape_html(line) for line in text.split("\n"))

    def empty() -> dict[str, Any]:
        return {"bold": False, "italic": False, "underline": False}

    def apply_runs(offset: int, base: dict[str, Any]) -> dict[str, Any]:
        out = dict(base)
        for run in runs:
            if offset < run["start"] or offset >= run["end"]:
                continue
            for key in ("bold", "italic", "underline", "size", "color", "fontFamily"):
                if run.get(key) is not None:
                    out[key] = run[key]
        return out

    segments: list[str] = []
    offset = 0
    inherited = empty()
    for line_index, line in enumerate(text.split("\n")):
        if line_index > 0:
            segments.append("<br/>")
            inherited = empty()
            offset += 1
        buffer = ""
        buf_style = empty()
        for ch in line:
            source = char_styles.get(offset)
            if source:
                source_style = {"bold": bool(source.get("bold")), "italic": bool(source.get("italic")), "underline": False}
            else:
                source_style = dict(inherited)
            style = apply_runs(offset, source_style)
            if buffer and style != buf_style:
                segments.append(_wrap_run(buffer, buf_style))
                buffer = ""
            if not buffer:
                buf_style = style
            buffer += _escape_html(ch)
            inherited = style
            offset += _u16len(ch)
        if buffer:
            segments.append(_wrap_run(buffer, buf_style))
    return "".join(segments)


# --------------------------------------------------------------------------- #
# Reading helpers
# --------------------------------------------------------------------------- #


def summarize_block(block: dict[str, Any]) -> dict[str, Any]:
    """Compact, agent-facing view of one layout block."""
    dominant = pick_dominant_span(block.get("spans", [])) or {}
    return {
        "block_id": block.get("id"),
        "page": block.get("page"),
        "role": block.get("role"),
        "text": block_text(block),
        "font": fonts.clean_font_display_name(dominant.get("font")) or "Helvetica",
        "size": dominant.get("size"),
        "bold": dominant.get("bold"),
        "italic": dominant.get("italic"),
        "color": dominant.get("color"),
        "align": block.get("align"),
        # [x0, y0, x1, y1] as fractions of the page, origin top-left.
        "bbox_norm": [round(float(v), 4) for v in block.get("bboxNorm", [])],
    }


def find_block(layout: dict[str, Any], block_id: str) -> dict[str, Any] | None:
    for page in layout.get("pages", []):
        for block in page.get("blocks", []):
            if block.get("id") == block_id:
                return block
    return None


def get_page(layout: dict[str, Any], page_number: int) -> dict[str, Any] | None:
    for page in layout.get("pages", []):
        if page.get("page") == page_number:
            return page
    return None


def _page_char_stream(page: dict[str, Any]) -> list[tuple[str, tuple[float, float, float, float] | None]]:
    """Every character of a page in reading order with its glyph box (PDF points)."""
    stream: list[tuple[str, tuple[float, float, float, float] | None]] = []
    for block in page.get("blocks", []):
        for span in block.get("spans", []):
            chars = span.get("chars") or []
            glyph_index = 0
            for ch in str(span.get("text", "")):
                if ch in "\n\r":
                    stream.append((" ", None))
                    continue
                glyph = chars[glyph_index] if glyph_index < len(chars) else None
                glyph_index += 1
                bbox = tuple(glyph["bbox"]) if glyph and glyph.get("bbox") else None
                stream.append((ch, bbox))  # type: ignore[arg-type]
        stream.append((" ", None))  # block boundary
    return stream


def find_text_rects(page: dict[str, Any], needle: str) -> list[list[dict[str, float]]]:
    """Locate ``needle`` on a page.

    Returns one entry per occurrence; each entry is a list of rects (one per text
    line the occurrence spans) as ``{x, y, w, h}`` fractions of the page, the same
    shape a text selection produces in the Viewer. Matching ignores differences in
    whitespace and, when there is no exact-case match, letter case.
    """
    tokens = needle.split()
    if not tokens:
        return []
    stream = _page_char_stream(page)
    # Build the haystack one UTF-16-agnostic character at a time so match indices
    # map straight back onto ``stream``.
    haystack = "".join(ch if len(ch) == 1 else "?" for ch, _ in stream)
    pattern = r"\s+".join(re.escape(token) for token in tokens)
    matches = list(re.finditer(pattern, haystack))
    if not matches:
        matches = list(re.finditer(pattern, haystack, flags=re.IGNORECASE))
    width = float(page.get("width") or 0)
    height = float(page.get("height") or 0)
    if width <= 0 or height <= 0:
        return []

    occurrences: list[list[dict[str, float]]] = []
    for match in matches:
        lines: list[list[float]] = []  # [x0, y0, x1, y1] per visual line
        for index in range(match.start(), match.end()):
            ch, bbox = stream[index]
            if bbox is None or ch.isspace() and not lines:
                continue
            x0, y0, x1, y1 = bbox
            if x1 <= x0 or y1 <= y0:
                continue
            current = lines[-1] if lines else None
            # Same line when the vertical extents overlap by more than half a glyph.
            if current is not None:
                overlap = min(current[3], y1) - max(current[1], y0)
                same_line = overlap > 0.5 * min(current[3] - current[1], y1 - y0) and x0 >= current[0] - 1
            else:
                same_line = False
            if same_line and current is not None:
                current[0] = min(current[0], x0)
                current[1] = min(current[1], y0)
                current[2] = max(current[2], x1)
                current[3] = max(current[3], y1)
            else:
                lines.append([x0, y0, x1, y1])
        rects = []
        for x0, y0, x1, y1 in lines:
            x = max(0.0, x0 / width)
            y = max(0.0, y0 / height)
            rects.append(
                {
                    "x": x,
                    "y": y,
                    "w": min(1 - x, (x1 - x0) / width),
                    "h": min(1 - y, (y1 - y0) / height),
                }
            )
        if rects:
            occurrences.append(rects)
    return occurrences
