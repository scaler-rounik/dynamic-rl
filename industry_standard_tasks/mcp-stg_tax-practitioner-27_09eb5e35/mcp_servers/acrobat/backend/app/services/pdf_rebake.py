"""PyMuPDF-driven PDF rebake.

Takes the original uploaded PDF + the user's text/image edit overrides and
produces a new PDF where every change is baked into the actual content
streams — no JSON sidecar, no client-side overlay needed for the result to
look correct in every PDF reader (Preview, Acrobat, Chrome, etc.).

Pipeline per page:

1. Load layout cache to find each block's bbox/spans/role.
2. For every block_id with an entry in ``edits``:
   - Mark the block's bbox for redaction (erase the original glyphs while
     preserving any image content that overlaps — the image handling is
     done separately below).
3. For every image_id with an entry in ``image_edits``:
   - "delete": redact the bbox.
   - "transform": redact + reinsert image bytes at the new bbox.
   - "replace": redact + insert *replacement* file bytes at the new bbox.
4. ``page.apply_redactions(...)`` once per page — atomic, so the page never
   ends up half-redacted on error.
5. For each redacted block, ``page.insert_htmlbox(rect, ...)`` with the
   user's chosen content + style so inline bold / italic / underline runs
   survive export. Plain ``insert_textbox`` remains the fallback for rare
   fit or parser failures.

Annotations (highlights / shapes / freehand / form-fills) are intentionally
left alone for now — they live in a sibling table (``pdf_annotations``)
and would be Phase 6 work to convert into native PDF annotations.
"""

from __future__ import annotations

import html as html_lib
import io
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

import pymupdf

from app.schemas.pdf_annotations import AnnotationItem
from app.schemas.pdf_edits import (
    BlockEditPayload,
    ImageDeleteEdit,
    ImageEditPayload,
    ImageReplaceEdit,
    ImageTransformEdit,
)
from app.schemas.pdf_layout import LayoutBlock, LayoutImage, LayoutResponse


# Built-in PyMuPDF font keys keyed off the start of the source font's
# PostScript name. Custom fonts would require embedding the actual binary
# (TTF/OTF) into the PDF — a Phase 6 polish item. For MVP we map onto the
# 14 standard PDF base fonts, which every reader can render natively.
def _builtin_font_for(font_name: str, bold: bool, italic: bool) -> str:
    name = font_name.lower()
    # Strip any pdfjs/pymupdf subset prefix ("ABCDEF+") before matching.
    if "+" in name:
        name = name.split("+", 1)[1]
    if "courier" in name or "mono" in name or "code" in name:
        return "cour" if not (bold or italic) else (
            "cobo" if bold and not italic else "coit" if italic and not bold else "cobi"
        )
    if "times" in name or "tnr" in name or "georgia" in name or "garamond" in name or "tinos" in name:
        return "tiro" if not (bold or italic) else (
            "tibo" if bold and not italic else "tiit" if italic and not bold else "tibi"
        )
    # Default to Helvetica family — matches the most common sans-serif PDFs.
    return "helv" if not (bold or italic) else (
        "hebo" if bold and not italic else "heit" if italic and not bold else "hebi"
    )


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    """#rrggbb → (r, g, b) on 0..1."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (0.0, 0.0, 0.0)
    try:
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
    except ValueError:
        return (0.0, 0.0, 0.0)
    return (r, g, b)


def _align_to_pymupdf(align: str) -> int:
    return {"left": 0, "center": 1, "right": 2, "justify": 3}.get(align, 0)


def _html_font_family_for(font_name: str) -> str:
    """Map the edited font name to a CSS family insert_htmlbox understands."""
    name = font_name.lower()
    if "+" in name:
        name = name.split("+", 1)[1]
    if "courier" in name or "mono" in name or "code" in name:
        return "Courier, monospace"
    if "times" in name or "tnr" in name or "georgia" in name or "garamond" in name or "tinos" in name:
        return "Times, serif"
    return "Helvetica, sans-serif"


class _EditableHtmlSanitizer(HTMLParser):
    """Keep only inline formatting tags supported by the editor/export path."""

    _INLINE_TAGS = {"b", "strong", "i", "em", "u"}
    _SPAN_STYLE_PROPS = {"font-size", "color", "font-family"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self._INLINE_TAGS:
            out_tag = "b" if tag == "strong" else "i" if tag == "em" else tag
            self.parts.append(f"<{out_tag}>")
        elif tag == "span":
            style = _sanitize_inline_span_style(dict(attrs).get("style") or "")
            if style:
                self.parts.append(
                    f'<span style="{html_lib.escape(style, quote=True)}">'
                )
            else:
                self.parts.append("<span>")
        elif tag == "br":
            self.parts.append("<br/>")
        elif tag in {"p", "div"} and self.parts:
            self.parts.append("<br/>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self._INLINE_TAGS:
            out_tag = "b" if tag == "strong" else "i" if tag == "em" else tag
            self.parts.append(f"</{out_tag}>")
        elif tag == "span":
            self.parts.append("</span>")

    def handle_data(self, data: str) -> None:
        self.parts.append(html_lib.escape(data, quote=False))


def _sanitize_edit_html(value: str) -> str:
    parser = _EditableHtmlSanitizer()
    try:
        parser.feed(value)
        parser.close()
    except Exception:
        return html_lib.escape(value, quote=False)
    # Browser contentEditable often produces repeated wrapper breaks around
    # pasted paragraphs. Collapse runs so insert_htmlbox sees clean line flow.
    out = "".join(parser.parts)
    out = re.sub(r"(?:<br/>\s*){3,}", "<br/><br/>", out)
    return out


def _sanitize_inline_span_style(style: str) -> str:
    """Keep only the inline declarations emitted by PdfScene serialization."""
    declarations: list[str] = []
    for raw_part in style.split(";"):
        if ":" not in raw_part:
            continue
        prop, raw_value = raw_part.split(":", 1)
        prop = prop.strip().lower()
        value = raw_value.strip()
        if prop not in _EditableHtmlSanitizer._SPAN_STYLE_PROPS:
            continue
        if prop == "font-size":
            if re.fullmatch(r"\d+(?:\.\d+)?pt", value):
                declarations.append(f"{prop}: {value}")
            continue
        if prop == "color":
            if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                declarations.append(f"{prop}: {value}")
            continue
        if prop == "font-family":
            if re.fullmatch(r"""[\w\s,'"\-]+""", value):
                declarations.append(f"{prop}: {value}")
            continue
    return "; ".join(declarations)


def _plain_text_to_html(value: str) -> str:
    return "<br/>".join(html_lib.escape(part, quote=False) for part in value.splitlines())


def _html_for_edit(edit: BlockEditPayload) -> str:
    # Rich-HTML path (per-run styling from PdfScene): inline spans may
    # individually set or clear bold/italic/underline. Forcing block-wide
    # <b>/<i>/<u> wrappers would override those per-run choices, so emit
    # the block-level emphasis as semantic container classes instead and
    # let _css_for_edit's selectors apply weight/style at the container.
    if edit.content_html:
        inner = _sanitize_edit_html(edit.content_html)
        classes = ["pdf-edit-block"]
        if edit.bold:
            classes.append("bold")
        if edit.italic:
            classes.append("italic")
        if edit.underline:
            classes.append("underline")
        return f'<div class="{" ".join(classes)}">{inner}</div>'

    # Plain-text path: keep the existing emphasis-wrapper behavior since
    # there are no inner spans whose styling could be clobbered.
    inner = _plain_text_to_html(edit.content)
    if edit.underline:
        inner = f"<u>{inner}</u>"
    if edit.italic:
        inner = f"<i>{inner}</i>"
    if edit.bold:
        inner = f"<b>{inner}</b>"
    return f'<div class="pdf-edit-block">{inner}</div>'


def _css_for_edit(edit: BlockEditPayload) -> str:
    family = _html_font_family_for(edit.font)
    align = (
        edit.align
        if edit.align in {"left", "center", "right", "justify"}
        else "left"
    )
    return (
        ".pdf-edit-block { "
        f"font-family: {family}; "
        f"font-size: {edit.size}pt; "
        f"color: {edit.color}; "
        f"text-align: {align}; "
        f"line-height: {edit.line_height}; "
        "margin: 0; "
        "} "
        # Block-level emphasis applied via container classes on the rich-HTML
        # path so inline spans inside can still set or clear the same fields.
        ".pdf-edit-block.bold { font-weight: bold; } "
        ".pdf-edit-block.italic { font-style: italic; } "
        ".pdf-edit-block.underline { text-decoration: underline; } "
        "b { font-weight: bold; } "
        "i { font-style: italic; } "
        "u { text-decoration: underline; }"
    )


@dataclass
class _BlockApply:
    """Pending text edit to apply to a page."""

    bbox: tuple[float, float, float, float]
    edit: BlockEditPayload


@dataclass
class _ImageApply:
    """Pending image edit to apply to a page."""

    original_bbox: tuple[float, float, float, float]
    edit: ImageEditPayload
    # Resolved replacement bytes (only set for "replace"); read at resolve time
    # so the rebake doesn't hit the filesystem inside the per-page loop.
    replacement_bytes: bytes | None = None
    # True for "figure" entries (vector-drawing clusters). Figures have no
    # xref, so the rebake rasterizes the original page region instead of
    # extracting an image XObject to recover the pixels.
    is_figure: bool = False
    # Pre-redaction pixmap for figures (captured before redactions wipe the
    # vector strokes from the page). Set during _apply_to_page; ignored for
    # raster images.
    figure_pixmap: pymupdf.Pixmap | None = None


def rebake_pdf(
    pdf_path: Path,
    layout: LayoutResponse,
    text_edits: dict[str, BlockEditPayload],
    image_edits: dict[str, ImageEditPayload],
    replacement_bytes_by_file_id: dict[str, bytes],
    annotations: list[AnnotationItem] | None = None,
) -> bytes:
    """Apply edits to ``pdf_path`` and return the new PDF as bytes.

    ``layout`` provides per-block geometry the rebake needs to know what
    region to redact. ``replacement_bytes_by_file_id`` maps a replacement
    file id (from ``ImageReplaceEdit.replace_file_id``) to its raw bytes.

    ``annotations`` (optional): list of stored UI annotations to bake as
    native PDF annotations on the output. Highlights/underlines/strikeouts
    become text-markup annotations; rectangles/circles/lines/arrows
    become shape annotations; freehand draw becomes an ink annotation;
    text-box becomes a free-text annotation. Form-fill glyphs are
    rendered as drawn text.
    """
    blocks_by_id: dict[str, LayoutBlock] = {}
    images_by_id: dict[str, LayoutImage] = {}
    for p in layout.pages:
        for b in p.blocks:
            blocks_by_id[b.id] = b
        for i in p.images:
            images_by_id[i.id] = i

    # Group edits by page to minimize document opens.
    page_text_edits: dict[int, list[_BlockApply]] = {}
    for block_id, edit in text_edits.items():
        block = blocks_by_id.get(block_id)
        if block is None:
            continue  # orphaned edit (block id not in current layout) — skip
        page_text_edits.setdefault(block.page, []).append(
            _BlockApply(bbox=block.bbox, edit=edit)
        )

    page_image_edits: dict[int, list[_ImageApply]] = {}
    for image_id, image_edit in image_edits.items():
        image = images_by_id.get(image_id)
        if image is None:
            continue
        replacement_bytes: bytes | None = None
        if isinstance(image_edit, ImageReplaceEdit):
            replacement_bytes = replacement_bytes_by_file_id.get(
                image_edit.replace_file_id
            )
            if replacement_bytes is None:
                continue  # replacement file missing — skip rather than error
        page_image_edits.setdefault(image.page, []).append(
            _ImageApply(
                original_bbox=image.bbox,
                edit=image_edit,
                replacement_bytes=replacement_bytes,
                is_figure=image.kind == "figure",
            )
        )

    page_annotations: dict[int, list[AnnotationItem]] = {}
    for annot in annotations or []:
        page_annotations.setdefault(annot.page, []).append(annot)

    doc = pymupdf.open(str(pdf_path))
    try:
        for page_index in range(doc.page_count):
            page_num = page_index + 1  # layout uses 1-based page numbers
            page = doc.load_page(page_index)
            text_apply = page_text_edits.get(page_num, [])
            image_apply = page_image_edits.get(page_num, [])
            page_annots = page_annotations.get(page_num, [])
            if not text_apply and not image_apply and not page_annots:
                continue
            _apply_to_page(page, text_apply, image_apply, layout, page_num)
            if page_annots:
                _apply_annotations_to_page(page, page_annots)
        # Save with garbage collection + clean to drop redacted-out objects.
        out = io.BytesIO()
        doc.save(out, garbage=3, clean=True, deflate=True)
        return out.getvalue()
    finally:
        doc.close()


def _apply_to_page(
    page: pymupdf.Page,
    text_apply: list[_BlockApply],
    image_apply: list[_ImageApply],
    layout: LayoutResponse,
    page_num: int,
) -> None:
    page_layout = next((p for p in layout.pages if p.page == page_num), None)
    width = page_layout.width if page_layout else float(page.rect.width)
    height = page_layout.height if page_layout else float(page.rect.height)

    # 1. Mark every redaction site (text bboxes + image deletes/transforms).
    for ta in text_apply:
        rect = pymupdf.Rect(*ta.bbox)
        # Default white fill keeps a clean canvas before we redraw the
        # edited text. PyMuPDF accepts (r, g, b) floats on 0..1.
        page.add_redact_annot(rect, fill=(1.0, 1.0, 1.0))

    # Image edits redact whether they're delete, transform, or replace —
    # all three need the original to vanish before we either drop it or
    # paint something at a new location.
    for ia in image_apply:
        rect = pymupdf.Rect(*ia.original_bbox)
        # For figures we MUST capture the rasterized pixels *before* the
        # redaction wipes the vector strokes from the page. Use a 2× zoom
        # so the rasterized chart stays sharp at typical reader zoom.
        if ia.is_figure and isinstance(ia.edit, ImageTransformEdit):
            try:
                ia.figure_pixmap = page.get_pixmap(
                    clip=rect, matrix=pymupdf.Matrix(2.0, 2.0), alpha=False
                )
            except Exception:
                ia.figure_pixmap = None
        page.add_redact_annot(rect)

    # 2. Apply redactions atomically. The integer flag (0) is pymupdf's
    # PDF_REDACT_IMAGE_NONE — keeps embedded images that *overlap* a text
    # redaction intact (we only want to wipe glyphs, not images sharing
    # the bbox). Using the literal so mypy doesn't complain about the
    # untyped module attribute on older pymupdf type stubs.
    page.apply_redactions(images=0)

    # 3. Re-insert text on the now-empty rects.
    for ta in text_apply:
        edit = ta.edit
        # The redaction in step 1 always uses ``ta.bbox`` (original) so the
        # rasterized glyphs disappear from their original location. For
        # placement, if the user resized the block via the corner handles
        # we honor their new rect (box_norm); otherwise we paint into the
        # original rect.
        if edit.box_norm is not None:
            rect = _bbox_to_rect(edit.box_norm, width, height)
        else:
            rect = pymupdf.Rect(*ta.bbox)
        font_key = _builtin_font_for(edit.font, edit.bold, edit.italic)
        color = _hex_to_rgb01(edit.color)
        align = _align_to_pymupdf(edit.align)
        inserted_with_html = False
        try:
            spare_height, _scale = page.insert_htmlbox(
                rect,
                _html_for_edit(edit),
                css=_css_for_edit(edit),
                scale_low=1,
            )
            inserted_with_html = spare_height >= 0
        except Exception:
            inserted_with_html = False
        if not inserted_with_html:
            # `insert_textbox` returns a negative number when the text didn't
            # fit. We don't error on that — the user's intent is the new
            # content, and clipping is a fair signal. The frontend's reflow
            # already grew the on-screen block, so backend clipping is rare.
            page.insert_textbox(
                rect,
                edit.content,
                fontname=font_key,
                fontsize=edit.size,
                color=color,
                align=align,
            )

    # 4. Re-insert moved/transformed/replaced images.
    for ia in image_apply:
        if isinstance(ia.edit, ImageDeleteEdit):
            continue  # nothing to put back
        if isinstance(ia.edit, ImageTransformEdit):
            # Move/resize: re-render the original pixels at the new bbox.
            # Two paths:
            #   * Raster image: pull the embedded image XObject by xref via
            #     Pixmap.
            #   * Figure (vector cluster): rasterize the original page
            #     region with `page.get_pixmap(clip=...)`. The rasterization
            #     happens *after* redaction marking but *before*
            #     apply_redactions ran, so it captures the un-erased
            #     drawings.
            new_rect = _bbox_to_rect(ia.edit.bbox_norm, width, height)
            try:
                if ia.is_figure:
                    pixmap = ia.figure_pixmap  # captured before apply_redactions
                    if pixmap is None:
                        raise RuntimeError("figure pixmap was not captured")
                    page.insert_image(new_rect, pixmap=pixmap, keep_proportion=False)
                else:
                    pixmap = pymupdf.Pixmap(page.parent, _find_xref(page, ia.original_bbox))
                    page.insert_image(new_rect, pixmap=pixmap, keep_proportion=False)
            except Exception:
                # If we can't recover the pixels (vector image, complex
                # color space, etc.) we fall back to a placeholder rectangle
                # so the user can see something happened.
                page.draw_rect(new_rect, color=(0.85, 0.85, 0.85), fill=(0.95, 0.95, 0.95))
            continue
        if isinstance(ia.edit, ImageReplaceEdit):
            new_rect = _bbox_to_rect(ia.edit.bbox_norm, width, height)
            if ia.replacement_bytes:
                page.insert_image(
                    new_rect,
                    stream=ia.replacement_bytes,
                    keep_proportion=False,
                )
            continue


def _bbox_to_rect(
    bbox_norm: Iterable[float],
    width: float,
    height: float,
) -> pymupdf.Rect:
    nx0, ny0, nx1, ny1 = list(bbox_norm)
    return pymupdf.Rect(nx0 * width, ny0 * height, nx1 * width, ny1 * height)


def _apply_annotations_to_page(
    page: pymupdf.Page,
    annots: list[AnnotationItem],
) -> None:
    """Bake stored UI annotations onto the page as native PDF annotations.

    Coordinate convention: AnnotationItem.rects/points are normalized
    0..1 to the page's CSS-space dimensions (top-left origin, y grows down)
    — same convention PyMuPDF uses for ``page.rect``, so we just multiply
    by the page width/height to get user-space rects.
    """
    width = float(page.rect.width)
    height = float(page.rect.height)
    for a in annots:
        try:
            color_rgb = _hex_to_rgb01(a.color)
            opacity = a.opacity if a.opacity is not None else _default_opacity(a.kind)
            if a.kind in ("highlight", "underline", "strikethrough"):
                quads = []
                for r in a.rects:
                    rect = pymupdf.Rect(
                        r.x * width,
                        r.y * height,
                        (r.x + r.w) * width,
                        (r.y + r.h) * height,
                    )
                    quads.append(rect.quad)
                if not quads:
                    continue
                if a.kind == "highlight":
                    annot = page.add_highlight_annot(quads)
                elif a.kind == "underline":
                    annot = page.add_underline_annot(quads)
                else:
                    annot = page.add_strikeout_annot(quads)
                annot.set_colors(stroke=color_rgb)
                annot.set_opacity(opacity)
                annot.update()
            elif a.kind in ("rectangle", "circle"):
                if not a.rects:
                    continue
                r = a.rects[0]
                rect = pymupdf.Rect(
                    r.x * width,
                    r.y * height,
                    (r.x + r.w) * width,
                    (r.y + r.h) * height,
                )
                annot = (
                    page.add_rect_annot(rect)
                    if a.kind == "rectangle"
                    else page.add_circle_annot(rect)
                )
                annot.set_colors(stroke=color_rgb)
                annot.set_opacity(opacity)
                stroke_w = a.stroke_width or 1.5
                annot.set_border(width=stroke_w)
                annot.update()
            elif a.kind in ("line", "arrow"):
                if not a.rects:
                    continue
                r = a.rects[0]
                p1 = pymupdf.Point(r.x * width, r.y * height)
                p2 = pymupdf.Point((r.x + r.w) * width, (r.y + r.h) * height)
                annot = page.add_line_annot(p1, p2)
                annot.set_colors(stroke=color_rgb)
                annot.set_opacity(opacity)
                if a.kind == "arrow":
                    # PyMuPDF: line endings via set_line_ends(start, end).
                    # "OpenArrow" gives the standard arrowhead at the end.
                    try:
                        annot.set_line_ends(
                            pymupdf.PDF_ANNOT_LE_NONE,  # type: ignore[attr-defined]
                            pymupdf.PDF_ANNOT_LE_OPEN_ARROW,  # type: ignore[attr-defined]
                        )
                    except Exception:
                        # Older pymupdf — name strings work as fallback.
                        try:
                            annot.set_line_ends("None", "OpenArrow")
                        except Exception:
                            pass
                stroke_w = a.stroke_width or 1.5
                annot.set_border(width=stroke_w)
                annot.update()
            elif a.kind == "draw":
                # Free-draw points — emit as an Ink annotation. Group all
                # points into a single stroke (we don't track stroke
                # boundaries on the frontend yet).
                pts = a.points or []
                if not pts:
                    continue
                stroke = [
                    pymupdf.Point(pt.x * width, pt.y * height) for pt in pts
                ]
                annot = page.add_ink_annot([stroke])
                annot.set_colors(stroke=color_rgb)
                annot.set_opacity(opacity)
                stroke_w = a.stroke_width or 1.5
                annot.set_border(width=stroke_w)
                annot.update()
            elif a.kind == "text-box":
                if not a.rects or not a.text:
                    continue
                r = a.rects[0]
                rect = pymupdf.Rect(
                    r.x * width,
                    r.y * height,
                    (r.x + r.w) * width,
                    (r.y + r.h) * height,
                )
                font_size = a.font_size or 12.0
                annot = page.add_freetext_annot(
                    rect,
                    a.text,
                    fontsize=font_size,
                    text_color=color_rgb,
                    fill_color=(1, 1, 1),
                )
                annot.set_opacity(opacity)
                annot.update()
            # Form-fill glyph annotations (fill-check / fill-cross / etc.)
            # don't have a native PDF analog — skip for now. The frontend
            # still shows them as overlays; bake them as drawn shapes in
            # a follow-up.
        except Exception:
            # One bad annotation shouldn't tank the whole rebake — skip
            # and continue with the rest.
            continue


def _default_opacity(kind: str) -> float:
    return 0.45 if kind == "highlight" else 1.0


def _find_xref(page: pymupdf.Page, original_bbox: tuple[float, float, float, float]) -> int:
    """Best-effort reverse lookup: find the xref of the image embedded at
    ``original_bbox``. Returns 0 (which makes Pixmap fail and the caller
    fall back) when no match is found."""
    try:
        info = page.get_image_info(xrefs=True)
    except Exception:
        return 0
    target_cx = (original_bbox[0] + original_bbox[2]) / 2
    target_cy = (original_bbox[1] + original_bbox[3]) / 2
    best_xref = 0
    best_dist = float("inf")
    for entry in info or []:
        bbox_raw = entry.get("bbox")
        if not bbox_raw:
            continue
        try:
            x0, y0, x1, y1 = (float(v) for v in bbox_raw)
        except (ValueError, TypeError):
            continue
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2
        dist = (cx - target_cx) ** 2 + (cy - target_cy) ** 2
        if dist < best_dist:
            best_dist = dist
            best_xref = int(entry.get("xref", 0) or 0)
    return best_xref


__all__ = ["rebake_pdf"]
