"""PyMuPDF-driven layout analysis for the in-place PDF editor.

Returns role-tagged text blocks (paragraph / heading / cell / caption /
header / footer), embedded images, plus detected columns and tables. The
output is what the frontend's ``EditsContext`` consumes to drive overlays —
each block carries enough metadata to render its text the way it appeared
in the original PDF (real font name + size + color + alignment).

We layer a few simple geometric heuristics over PyMuPDF's primitives:

* **Block role**: PyMuPDF gives us paragraph-level blocks. We classify each
  by font size relative to the page median (heading), position on the page
  (header/footer), and table membership (cell).
* **Columns**: project block bboxes onto the x-axis and look for vertical
  whitespace bands wider than ~1.5x median line height.
* **Tables**: union of vector-line grids (page.get_drawings) and geometric
  alignment (rows of blocks sharing baselines + columns of blocks sharing
  x-edges). Each cell becomes a block tagged with ``table_id`` + indices.

Block ids are quantized hashes — they survive minor re-renders so saved
edits hydrate against the same blocks across reopens.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import math
import re
import statistics
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal, cast

import pymupdf

from app.schemas.pdf_layout import (
    Align,
    BlockRole,
    ColumnHint,
    LayoutBlock,
    LayoutChar,
    LayoutImage,
    LayoutResponse,
    LayoutSpan,
    PageLayout,
    TableHint,
)

CURRENT_LAYOUT_VERSION = 12

# Quantization step for stable block ids — coordinates are rounded to the
# nearest 4 PDF units before hashing so a re-rendered PDF whose blocks
# shift by a fraction of a unit still hashes to the same id.
_QUANT = 4


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def analyze_pdf(pdf_path: Path, file_id: str) -> LayoutResponse:
    """Return the full layout for every page of the PDF at ``pdf_path``."""
    doc = pymupdf.open(str(pdf_path))
    try:
        pages = [_analyze_page(doc, page_num) for page_num in range(1, doc.page_count + 1)]
        return LayoutResponse(
            file_id=file_id,
            version=CURRENT_LAYOUT_VERSION,
            page_count=doc.page_count,
            pages=pages,
        )
    finally:
        doc.close()


def analyze_pdf_page(pdf_path: Path, file_id: str, page_num: int) -> LayoutResponse:
    """Single-page variant — ``page_num`` is 1-based.

    Returned response has ``page_count`` set to the document total but
    only the requested page in ``pages``.
    """
    doc = pymupdf.open(str(pdf_path))
    try:
        if page_num < 1 or page_num > doc.page_count:
            raise ValueError(
                f"page_num {page_num} out of range (doc has {doc.page_count} pages)"
            )
        return LayoutResponse(
            file_id=file_id,
            version=CURRENT_LAYOUT_VERSION,
            page_count=doc.page_count,
            pages=[_analyze_page(doc, page_num)],
        )
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Page analysis
# ---------------------------------------------------------------------------


@dataclass
class _CharIn:
    """Internal representation of one PyMuPDF rawdict character."""

    c: str
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float] | None = None


@dataclass
class _SpanIn:
    """Internal representation of a PyMuPDF span before normalization."""

    text: str
    font: str
    size: float
    color_int: int
    flags: int
    bbox: tuple[float, float, float, float]
    chars: list[_CharIn] = field(default_factory=list)


@dataclass
class _BlockIn:
    """Internal representation before assigning role/column/table."""

    bbox: tuple[float, float, float, float]
    spans: list[_SpanIn]
    line_height: float
    align: Align
    content_html: str | None = None
    role: BlockRole = "paragraph"
    column_id: str | None = None
    table_id: str | None = None
    row_index: int | None = None
    col_index: int | None = None


@dataclass
class _TableIn:
    bbox: tuple[float, float, float, float]
    rows: int
    cols: int
    cells: list[_BlockIn] = field(default_factory=list)


def _analyze_page(doc: pymupdf.Document, page_num: int) -> PageLayout:
    page = doc.load_page(page_num - 1)
    rotation = _normalize_rotation(page.rotation)
    rect = page.rect
    width = float(rect.width)
    height = float(rect.height)

    raw = page.get_text("rawdict")
    text_blocks = _extract_text_blocks(raw)
    html_lines = _extract_html_lines(page)
    font_lookup = _build_font_lookup(page)

    raster_images = _extract_images(page, page_num, width, height)
    drawings = _safe_get_drawings(page)
    table_hints = _detect_tables(page_num, text_blocks, drawings, width, height)
    column_hints = _detect_columns(page_num, text_blocks, width, height)

    # Vector-figure clusters: charts/diagrams that aren't raster images but
    # behave like one for the editor (movable as a unit). We pass tables in
    # so the figure clusterer doesn't re-emit them as figures.
    figure_images = _extract_figures(
        page_num,
        drawings,
        width,
        height,
        existing_image_bboxes=[img.bbox for img in raster_images],
        table_bboxes=[t.bbox for t in table_hints],
    )

    images = raster_images + figure_images

    # Drop text blocks that are fully inside a figure cluster — those are
    # axis labels / caption fragments that should travel with the figure
    # when the user moves it, not be independently editable.
    if figure_images:
        text_blocks = _suppress_blocks_inside_figures(text_blocks, figure_images)

    # Some PDF generators (Canva, several InDesign presets) emit each line
    # as its own block. Walk the result, merging vertically-adjacent blocks
    # that share font/size/weight so the editor presents real paragraphs
    # instead of one box per line.
    text_blocks = _merge_paragraph_blocks(text_blocks)
    _seed_block_html(text_blocks, html_lines)

    _classify_roles(text_blocks, height)
    _assign_columns(text_blocks, column_hints)

    blocks_out = [
        _to_layout_block(b, page_num, width, height, font_lookup)
        for b in text_blocks
    ]

    return PageLayout(
        page=page_num,
        width=width,
        height=height,
        rotation=rotation,
        blocks=blocks_out,
        images=images,
        columns=column_hints,
        tables=table_hints,
    )


def _normalize_rotation(raw: int) -> Literal[0, 90, 180, 270]:
    norm = raw % 360
    if norm < 0:
        norm += 360
    if norm in (0, 90, 180, 270):
        return cast(Literal[0, 90, 180, 270], norm)
    # Rare/oddly-rotated PDFs — snap to nearest quadrant.
    snapped = min((0, 90, 180, 270), key=lambda x: abs(x - norm))
    return cast(Literal[0, 90, 180, 270], snapped)


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------


@dataclass
class _HtmlLine:
    """One line emitted by PyMuPDF's page.get_text("html")."""

    x: float
    y0: float
    y1: float
    html: str
    text: str


class _PyMuPdfHtmlLineParser(HTMLParser):
    """Extract sanitized per-line inline HTML from PyMuPDF's HTML output.

    PyMuPDF already detects span-level emphasis in its HTML renderer. We keep
    that semantic layer (<b>/<i>/<u>/<br>) and intentionally drop inline font
    styles so the editor's Format panel remains the source of truth for block-
    level font, size, color and alignment.
    """

    _INLINE_TAGS = {"b", "strong", "i", "em", "u"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[_HtmlLine] = []
        self._active: dict[str, float | list[str]] | None = None
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "p":
            style = dict(attrs).get("style") or ""
            top = _css_pt_value(style, "top")
            left = _css_pt_value(style, "left")
            line_height = _css_pt_value(style, "line-height")
            if top is None or left is None:
                self._active = None
                self._text_parts = []
                return
            self._active = {
                "x": left,
                "y0": top,
                "y1": top + (line_height or 0.0),
                "html": [],
            }
            self._text_parts = []
            return
        if self._active is None:
            return
        if tag in self._INLINE_TAGS:
            out_tag = "b" if tag == "strong" else "i" if tag == "em" else tag
            self._html_parts().append(f"<{out_tag}>")
        elif tag == "br":
            self._html_parts().append("<br/>")
            self._text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "p":
            if self._active is not None:
                html = "".join(self._html_parts()).strip()
                text = "".join(self._text_parts)
                if text.strip() and html:
                    self.lines.append(
                        _HtmlLine(
                            x=float(self._active["x"]),
                            y0=float(self._active["y0"]),
                            y1=float(self._active["y1"]),
                            html=html,
                            text=text,
                        )
                    )
            self._active = None
            self._text_parts = []
            return
        if self._active is None:
            return
        if tag in self._INLINE_TAGS:
            out_tag = "b" if tag == "strong" else "i" if tag == "em" else tag
            self._html_parts().append(f"</{out_tag}>")

    def handle_data(self, data: str) -> None:
        if self._active is None:
            return
        self._html_parts().append(html_lib.escape(data, quote=False))
        self._text_parts.append(data)

    def _html_parts(self) -> list[str]:
        if self._active is None:
            return []
        return self._active["html"]  # type: ignore[return-value]


def _css_pt_value(style: str, name: str) -> float | None:
    match = re.search(rf"(?:^|;)\s*{re.escape(name)}\s*:\s*(-?\d+(?:\.\d+)?)pt", style)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _extract_html_lines(page: pymupdf.Page) -> list[_HtmlLine]:
    """Return sanitized PyMuPDF HTML lines for block seeding."""
    try:
        html = page.get_text("html")
    except Exception:
        return []
    parser = _PyMuPdfHtmlLineParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        return []
    return _split_html_line_breaks(parser.lines)


def _split_html_line_breaks(lines: list[_HtmlLine]) -> list[_HtmlLine]:
    """Split PyMuPDF HTML paragraphs that contain visual ``<br/>`` lines.

    ``page.get_text("html")`` sometimes emits stacked visual lines as one
    absolutely-positioned ``<p>`` with ``<br/>`` children. Our editor blocks
    are already split by rawdict glyph geometry, so keeping that HTML as one
    seed would leak neighboring text into the selected block.
    """
    out: list[_HtmlLine] = []
    for line in lines:
        if "\n" not in line.text and "<br/>" not in line.html:
            out.append(line)
            continue
        text_parts = line.text.split("\n")
        html_parts = line.html.split("<br/>")
        if len(text_parts) != len(html_parts):
            out.append(line)
            continue
        line_step = max(1.0, line.y1 - line.y0)
        for index, (text, html) in enumerate(zip(text_parts, html_parts, strict=True)):
            if not text.strip() or not html.strip():
                continue
            y0 = line.y0 + index * line_step
            out.append(
                _HtmlLine(
                    x=line.x,
                    y0=y0,
                    y1=y0 + line_step,
                    html=html.strip(),
                    text=text,
                )
            )
    return out


def _seed_block_html(blocks: list[_BlockIn], html_lines: list[_HtmlLine]) -> None:
    """Attach PyMuPDF HTML runs to our editable blocks by geometry."""
    if not blocks or not html_lines:
        return
    for block in blocks:
        x0, y0, x1, y1 = block.bbox
        matched: list[_HtmlLine] = []
        vertical_pad = max(2.0, min(6.0, block.line_height * 0.25))
        for line in html_lines:
            line_mid = (line.y0 + line.y1) / 2.0
            if line_mid < y0 - vertical_pad or line_mid > y1 + vertical_pad:
                continue
            if line.x < x0 - 12.0 or line.x > x1 + 12.0:
                continue
            matched.append(line)
        if not matched:
            continue
        matched.sort(key=lambda line: (line.y0, line.x))
        block_text = _normalise_seed_text("".join(span.text for span in block.spans))
        matched_text = _normalise_seed_text("\n".join(line.text for line in matched))
        if block_text and matched_text and block_text != matched_text:
            continue
        block.content_html = "<br/>".join(line.html for line in matched)


def _normalise_seed_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _span_text(span: dict) -> str:
    """Return text for both PyMuPDF dict and rawdict span shapes."""
    text = span.get("text")
    if isinstance(text, str):
        return text
    chars = span.get("chars") or []
    out: list[str] = []
    for ch in chars:
        if not isinstance(ch, dict):
            continue
        c = ch.get("c", "")
        if isinstance(c, str):
            out.append(c)
    return "".join(out)


def _span_chars(span: dict) -> list[_CharIn]:
    """Extract rawdict character geometry from a PyMuPDF span."""
    raw_chars = span.get("chars") or []
    chars: list[_CharIn] = []
    for ch in raw_chars:
        if not isinstance(ch, dict):
            continue
        c = ch.get("c", "")
        if not isinstance(c, str) or not c:
            continue
        chars.append(
            _CharIn(
                c=c,
                bbox=_to_bbox(ch.get("bbox", (0, 0, 0, 0))),
                origin=_to_point(ch.get("origin")),
            )
        )
    return chars


def _line_segments(line: dict) -> list[dict]:
    """Split one PyMuPDF line into positioned design segments.

    PDF import needs object-like editing, not a single flowing HTML line
    spanning every item with the same baseline. When two spans on a line
    are separated by a large horizontal gap, they are visually separate
    design objects (classic footer left/right columns). Split them before
    paragraph merging so only true vertical continuations merge later.
    """
    spans = [s for s in line.get("spans", []) if _span_text(s).strip()]
    if len(spans) <= 1:
        return [line]

    ordered = sorted(spans, key=lambda s: (_to_bbox(s.get("bbox", (0, 0, 0, 0)))[0]))
    line_bbox = _to_bbox(line.get("bbox", (0, 0, 0, 0)))
    line_height = max(1.0, line_bbox[3] - line_bbox[1])
    split_gap = max(24.0, line_height * 2.4)

    segments: list[list[dict]] = []
    current: list[dict] = []
    current_right = -math.inf
    for span in ordered:
        bbox = _to_bbox(span.get("bbox", (0, 0, 0, 0)))
        if current and bbox[0] - current_right > split_gap:
            segments.append(current)
            current = [span]
        else:
            current.append(span)
        current_right = max(current_right, bbox[2])
    if current:
        segments.append(current)

    if len(segments) <= 1:
        return [line]

    out: list[dict] = []
    for segment in segments:
        bbox = _bbox_union([_to_bbox(s.get("bbox", (0, 0, 0, 0))) for s in segment])
        if bbox is None:
            continue
        seg_line = dict(line)
        seg_line["spans"] = segment
        seg_line["bbox"] = bbox
        out.append(seg_line)
    return out or [line]


def _extract_text_blocks(raw: dict) -> list[_BlockIn]:
    """Convert pymupdf's get_text('rawdict') output into our internal form.

    PyMuPDF groups text into 'blocks', but those blocks are not editor
    objects: they may contain separate design chunks sharing a baseline.
    We first split every line into horizontally coherent segments and
    emit each segment as an atomic positioned text object. A later pass
    merges only true vertical continuations with compatible style.
    """
    blocks_out: list[_BlockIn] = []
    for block in raw.get("blocks", []):
        # PyMuPDF tags image blocks with type=1; we handle those separately.
        if block.get("type", 0) != 0:
            continue
        page_lines = [
            seg
            for ln in block.get("lines", [])
            if ln.get("bbox")
            for seg in _line_segments(ln)
        ]
        if not page_lines:
            continue

        # Emit one positioned text object per visual line segment. A later
        # pass merges only true vertical continuations with matching style.
        for line in page_lines:
            line_text = "".join(_span_text(s) for s in line.get("spans", []))
            if not line_text.strip():
                continue
            sub = _build_sub_block([line])
            if sub is not None:
                blocks_out.append(sub)
    return blocks_out


def _build_sub_block(lines: list[dict]) -> _BlockIn | None:
    """Materialize one paragraph-level block from a contiguous group of
    PyMuPDF lines. Inserts ``\\n`` between lines so the original layout
    survives into the editor.
    """
    spans_in: list[_SpanIn] = []
    line_heights: list[float] = []
    line_x_origins: list[float] = []
    line_x_ends: list[float] = []

    min_x = math.inf
    min_y = math.inf
    max_x = -math.inf
    max_y = -math.inf

    for li, line in enumerate(lines):
        line_bbox = _to_bbox(line.get("bbox", (0, 0, 0, 0)))
        line_heights.append(line_bbox[3] - line_bbox[1])
        line_x_origins.append(line_bbox[0])
        line_x_ends.append(line_bbox[2])
        min_x = min(min_x, line_bbox[0])
        min_y = min(min_y, line_bbox[1])
        max_x = max(max_x, line_bbox[2])
        max_y = max(max_y, line_bbox[3])
        line_spans = line.get("spans", [])
        line_emitted = 0
        for span in line_spans:
            text = _span_text(span)
            if not text:
                continue
            spans_in.append(
                _SpanIn(
                    text=text,
                    font=span.get("font", "") or "",
                    size=float(span.get("size", 0.0)),
                    color_int=int(span.get("color", 0) or 0),
                    flags=int(span.get("flags", 0) or 0),
                    bbox=_to_bbox(span.get("bbox", (0, 0, 0, 0))),
                    chars=_span_chars(span),
                )
            )
            line_emitted += 1
        # Append a newline to the trailing span when more lines follow,
        # so the editor preserves the original visual line breaks rather
        # than letting the browser reflow everything to box width.
        if li < len(lines) - 1 and line_emitted > 0:
            spans_in[-1].text = spans_in[-1].text + "\n"

    if not spans_in:
        return None
    joined = "".join(s.text for s in spans_in)
    if not joined.strip():
        return None
    if min_x == math.inf:
        return None
    bbox: tuple[float, float, float, float] = (min_x, min_y, max_x, max_y)
    if (bbox[2] - bbox[0]) < 4 or (bbox[3] - bbox[1]) < 4:
        return None
    median_line_h = (
        statistics.median(line_heights) if line_heights else (bbox[3] - bbox[1])
    )
    align = _detect_alignment(bbox, line_x_origins, line_x_ends)
    return _BlockIn(
        bbox=bbox,
        spans=spans_in,
        line_height=float(median_line_h or 1.0),
        align=align,
    )


def _detect_alignment_from_spans(
    bbox: tuple[float, float, float, float],
    spans: list[_SpanIn],
) -> Align:
    """Re-detect alignment from a block's spans clustered into lines.

    Used after paragraph-merging across PyMuPDF blocks: each input block
    only saw its own line(s), so a single-line block always reported
    ``align="left"``. The merged result may span 5–10 lines that are
    actually justified, but inherits the first input's "left" because we
    didn't recompute. Reading alignment off the merged spans here picks
    up justify/center/right correctly without re-walking the source PDF.
    """
    if not spans:
        return "left"
    # Group spans into visual lines by quantized y-baseline. PyMuPDF
    # gives sub-pixel y values, so round to 1pt resolution to avoid two
    # adjacent characters from the same line landing in different
    # buckets.
    lines: dict[int, list[_SpanIn]] = {}
    for sp in spans:
        if not sp.text.strip():
            continue
        y_key = int(round(sp.bbox[1]))
        lines.setdefault(y_key, []).append(sp)
    if len(lines) < 2:
        return "left"
    line_x_origins: list[float] = []
    line_x_ends: list[float] = []
    for _, line_spans in sorted(lines.items()):
        line_x_origins.append(min(s.bbox[0] for s in line_spans))
        line_x_ends.append(max(s.bbox[2] for s in line_spans))
    return _detect_alignment(bbox, line_x_origins, line_x_ends)


def _detect_alignment(
    block_bbox: tuple[float, float, float, float],
    line_x_origins: list[float],
    line_x_ends: list[float],
) -> Align:
    if len(line_x_origins) < 2:
        return "left"
    bw = block_bbox[2] - block_bbox[0]
    if bw <= 0:
        return "left"
    left_var = max(line_x_origins) - min(line_x_origins)
    right_var = max(line_x_ends) - min(line_x_ends)
    # Tighter tolerances on shorter blocks; relax for wide ones.
    tol = max(2.0, bw * 0.02)
    left_consistent = left_var <= tol
    right_consistent = right_var <= tol
    if left_consistent and right_consistent and len(line_x_origins) >= 3:
        return "justify"
    # Justified prose typically has a *last line* that's shorter than the
    # block width — every line above the last is right-aligned to the
    # block, but the last is left-aligned and ends wherever the prose
    # naturally ends. Re-test ignoring the last line so those blocks
    # detect as justify.
    if (
        len(line_x_origins) >= 3
        and left_consistent
        and (max(line_x_ends[:-1]) - min(line_x_ends[:-1])) <= tol
        and line_x_ends[-1] <= max(line_x_ends[:-1]) + tol
    ):
        return "justify"
    if right_consistent and not left_consistent:
        # Lines share a right edge but not a left edge.
        # Could be "right" or "center" — center has its left edge wandering
        # around the block's midline.
        line_mids = [
            (o + e) / 2 for o, e in zip(line_x_origins, line_x_ends, strict=True)
        ]
        mid_var = max(line_mids) - min(line_mids)
        if mid_var <= tol:
            return "center"
        return "right"
    if left_consistent and not right_consistent:
        return "left"
    # Both vary together — likely centered.
    line_mids = [
        (o + e) / 2 for o, e in zip(line_x_origins, line_x_ends, strict=True)
    ]
    if max(line_mids) - min(line_mids) <= tol:
        return "center"
    return "left"


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------


def _extract_images(
    page: pymupdf.Page,
    page_num: int,
    width: float,
    height: float,
) -> list[LayoutImage]:
    out: list[LayoutImage] = []
    seen: set[tuple[int, tuple[int, int, int, int]]] = set()
    try:
        info = page.get_image_info(xrefs=True)
    except Exception:
        info = []
    for entry in info or []:
        xref = int(entry.get("xref", 0) or 0)
        bbox_raw = entry.get("bbox")
        if not bbox_raw or len(bbox_raw) != 4:
            continue
        raw_bbox = _to_bbox(bbox_raw)
        # PyMuPDF reports the *placement* bbox — for slide decks that bleed
        # an image past the page edge, that bbox can extend several units
        # outside the page rectangle. Clip to the page so the editor's
        # overlay never paints chrome past the page wrapper.
        clipped = (
            max(0.0, raw_bbox[0]),
            max(0.0, raw_bbox[1]),
            min(width, raw_bbox[2]),
            min(height, raw_bbox[3]),
        )
        if clipped[2] - clipped[0] <= 1 or clipped[3] - clipped[1] <= 1:
            continue
        # Skip full-bleed backgrounds — images covering ≥98% of the page
        # are decorative chrome the user doesn't want to drag (their
        # selection chrome would intercept clicks across the whole slide).
        clipped_area = (clipped[2] - clipped[0]) * (clipped[3] - clipped[1])
        page_area = max(width * height, 1.0)
        if clipped_area / page_area > 0.98:
            continue
        bbox = clipped
        # De-dupe identical placements (some PDFs report the same image
        # twice via different content streams).
        rounded: tuple[int, int, int, int] = (
            int(round(bbox[0])),
            int(round(bbox[1])),
            int(round(bbox[2])),
            int(round(bbox[3])),
        )
        key = (xref, rounded)
        if key in seen:
            continue
        seen.add(key)
        if bbox[2] - bbox[0] <= 0 or bbox[3] - bbox[1] <= 0:
            continue
        bbox_norm = _normalize_bbox(bbox, width, height)
        xref_hash = _stable_hash(f"img:{page_num}:{xref}", bbox)
        out.append(
            LayoutImage(
                id=xref_hash,
                page=page_num,
                bbox=bbox,
                bbox_norm=bbox_norm,
                rotation=0,
                xref=xref,
                xref_hash=xref_hash,
                kind="raster",
            )
        )
    return out


def _extract_figures(
    page_num: int,
    drawings: list[dict],
    width: float,
    height: float,
    *,
    existing_image_bboxes: list[tuple[float, float, float, float]],
    table_bboxes: list[tuple[float, float, float, float]],
) -> list[LayoutImage]:
    """Cluster vector drawings into figure regions (charts, diagrams).

    Charts and diagrams in PDFs are emitted as many small vector paths
    (axis lines, gridlines, bars, glyphs). PyMuPDF reports each as a
    separate drawing with a tight bbox; the editor needs them grouped so
    the user can move/resize the figure as a unit.

    The clusterer does a single agglomerative pass: drawings whose bboxes
    are within ``cluster_gap`` of each other (relative to the page width)
    merge into the same group. Output filters drop:

    * Clusters with too few drawings — likely page rules / dividers, not
      figures.
    * Clusters whose bbox is below a minimum area — same reason.
    * Clusters that overlap an existing raster image (the image already
      represents this region).
    * Clusters that match a detected table (cells are already movable as
      individual blocks, and a moved table would lose its in-cell text
      edits).
    """
    if not drawings:
        return []

    rects: list[tuple[float, float, float, float]] = []
    for dr in drawings:
        rect = dr.get("rect") if isinstance(dr, dict) else None
        if rect is None:
            continue
        bbox = _to_bbox(rect)
        if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
            continue
        # Skip page-spanning rules (header/footer dividers): drawings that
        # are >95% of the page width AND <2pt tall are almost always rules.
        w_pct = (bbox[2] - bbox[0]) / max(width, 1.0)
        h_pt = bbox[3] - bbox[1]
        if w_pct > 0.95 and h_pt < 2.0:
            continue
        rects.append(bbox)
    if not rects:
        return []

    # Tight gap so unrelated decorative vectors (sidebars, dividers, page
    # borders) don't chain into one giant cluster via small intermediate
    # drawings. Charts/diagrams have most of their pieces packed inside a
    # small bbox — 0.6% of the page diagonal is enough to merge a chart's
    # axis lines with its bars but loose enough to keep, say, a header
    # divider out of a body figure.
    cluster_gap = max(width, height) * 0.006
    parent = list(range(len(rects)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    # Spatial neighbor search is O(n²) here. Page-level vector counts are
    # typically <1000 and clustering only runs at layout-cache miss, so the
    # quadratic factor is acceptable.
    for i, ri in enumerate(rects):
        for j in range(i + 1, len(rects)):
            rj = rects[j]
            if _rect_distance(ri, rj) <= cluster_gap:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(len(rects)):
        groups.setdefault(find(i), []).append(i)

    page_area = max(width * height, 1.0)
    min_drawings = 12        # charts pack many strokes; loose vectors don't
    min_area_pct = 0.01      # 1% of page area
    max_area_pct = 0.40      # > 40% means we're clustering background art
    max_extent_pct = 0.85    # neither dimension may span almost the entire page

    out: list[LayoutImage] = []
    for members in groups.values():
        if len(members) < min_drawings:
            continue
        x0 = min(rects[i][0] for i in members)
        y0 = min(rects[i][1] for i in members)
        x1 = max(rects[i][2] for i in members)
        y1 = max(rects[i][3] for i in members)
        bbox: tuple[float, float, float, float] = (x0, y0, x1, y1)
        bw = x1 - x0
        bh = y1 - y0
        area = bw * bh
        area_pct = area / page_area
        if area_pct < min_area_pct or area_pct > max_area_pct:
            continue
        if bw / max(width, 1.0) > max_extent_pct and bh / max(height, 1.0) > max_extent_pct:
            # Both dimensions span the page — this is page-background art,
            # not a figure the user expects to move.
            continue
        # Skip if this cluster mostly overlaps an existing image / table.
        if _bbox_significantly_overlaps(bbox, existing_image_bboxes, threshold=0.6):
            continue
        if _bbox_significantly_overlaps(bbox, table_bboxes, threshold=0.6):
            continue
        bbox_norm = _normalize_bbox(bbox, width, height)
        figure_id = _stable_hash(f"fig:{page_num}", bbox)
        out.append(
            LayoutImage(
                id=figure_id,
                page=page_num,
                bbox=bbox,
                bbox_norm=bbox_norm,
                rotation=0,
                xref=-1,  # sentinel — figures are rasterized at rebake time
                xref_hash=figure_id,
                kind="figure",
            )
        )
    return out


def _rect_distance(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> float:
    """Minimum Euclidean distance between two axis-aligned rectangles."""
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def _bbox_significantly_overlaps(
    bbox: tuple[float, float, float, float],
    others: list[tuple[float, float, float, float]],
    *,
    threshold: float,
) -> bool:
    """True if ``bbox`` overlaps any of ``others`` by ≥ ``threshold`` of its area."""
    bx0, by0, bx1, by1 = bbox
    bw = bx1 - bx0
    bh = by1 - by0
    if bw <= 0 or bh <= 0:
        return False
    own_area = bw * bh
    for ox0, oy0, ox1, oy1 in others:
        ow_overlap = max(0.0, min(bx1, ox1) - max(bx0, ox0))
        oh_overlap = max(0.0, min(by1, oy1) - max(by0, oy0))
        if (ow_overlap * oh_overlap) / own_area >= threshold:
            return True
    return False


def _merge_paragraph_blocks(blocks: list[_BlockIn]) -> list[_BlockIn]:
    """Merge adjacent _BlockIn entries that look like one paragraph.

    Some PDF emitters (Canva, certain InDesign / Affinity exports) report
    each line as its own block. PyMuPDF then forwards them unchanged, so
    the editor's user clicks "the paragraph" and selects only the line
    they happen to land on. We post-process by walking blocks in reading
    order and joining entries in the same horizontal lane when:

    * They share the same dominant font, size, weight, italic, and color.
    * Their horizontal extents overlap by at least 50% of the smaller.
    * The vertical gap between them is at most ~60% of their median line
      height — generous enough to merge tight body copy, conservative
      enough to keep heading/body breaks intact.
    * The next block isn't already in a different table or column.
    """
    if len(blocks) <= 1:
        return blocks
    # Sort by reading order: top-to-bottom, then left-to-right.
    ordered = sorted(blocks, key=lambda b: (round(b.bbox[1], 1), round(b.bbox[0], 1)))
    out: list[_BlockIn] = []
    for blk in ordered:
        merge_idx = _find_merge_target(out, blk)
        if merge_idx < 0:
            out.append(blk)
            continue
        out[merge_idx] = _merge_two_blocks(out[merge_idx], blk)
    return out


def _find_merge_target(blocks: list[_BlockIn], nxt: _BlockIn) -> int:
    """Nearest prior block that can absorb ``nxt`` as a vertical continuation."""
    for i in range(len(blocks) - 1, -1, -1):
        if _blocks_should_merge(blocks[i], nxt):
            return i
    return -1


def _block_signature(b: _BlockIn) -> tuple[str, float, int, bool, int]:
    """Approximate paragraph fingerprint for merge eligibility.

    We pick the dominant span (longest by character count) and key off
    its (font, size, italic, color). Size is rounded to 0.5pt so a stray
    floating-point delta doesn't prevent an obvious merge.
    """
    sp = max(b.spans, key=lambda s: len(s.text), default=None) if b.spans else None
    if sp is None:
        return ("", 0.0, 0, False, 0)
    weight_token = _weight_token_in_name(sp.font)
    return (
        sp.font.split("+", 1)[-1].split("-", 1)[0].lower(),
        round(sp.size * 2) / 2,  # 0.5pt resolution
        weight_token,
        bool(sp.flags & 2) or "italic" in sp.font.lower() or "oblique" in sp.font.lower(),
        sp.color_int,
    )


def _weight_token_in_name(font: str) -> int:
    """Return the CSS weight token embedded in a PostScript font name.

    Used by the merger so two adjacent OpenSans-Light blocks merge but an
    OpenSans-Light block doesn't merge into an OpenSans-Bold below it.
    """
    return _font_weight(0, font)


def _blocks_should_merge(prev: _BlockIn, nxt: _BlockIn) -> bool:
    if prev.table_id != nxt.table_id:
        return False
    if prev.column_id != nxt.column_id:
        return False
    if _block_signature(prev) != _block_signature(nxt):
        return False
    # Geometry checks.
    px0, py0, px1, py1 = prev.bbox
    nx0, ny0, nx1, ny1 = nxt.bbox
    prev_height = max(py1 - py0, 1.0)
    nxt_height = max(ny1 - ny0, 1.0)
    # Vertical proximity. We compute gap as next.top - prev.bottom and
    # accept anything up to 60% of the median line height (typical body
    # copy lands at ~3-6pt gap on top of a 10-14pt line height).
    gap = ny0 - py1
    line_height = (prev_height + nxt_height) / 2
    if gap < -1.5:
        return False  # vertically overlapping — different layout, not a paragraph
    if gap > line_height * 0.6:
        return False
    # Horizontal alignment — must overlap by at least 50% of the narrower
    # block. Prevents merging a left-margin block into a centered title.
    overlap = min(px1, nx1) - max(px0, nx0)
    narrower = min(px1 - px0, nx1 - nx0)
    if narrower <= 0:
        return False
    if overlap < narrower * 0.5:
        return False
    return True


def _merge_two_blocks(a: _BlockIn, b: _BlockIn) -> _BlockIn:
    bbox = (
        min(a.bbox[0], b.bbox[0]),
        min(a.bbox[1], b.bbox[1]),
        max(a.bbox[2], b.bbox[2]),
        max(a.bbox[3], b.bbox[3]),
    )
    # Insert a single newline between merged blocks so the editor's
    # paragraph splitter (split on \n{2,} for blank-line separators)
    # treats them as one logical paragraph but preserves the original
    # line breaks for visual fidelity.
    bridge_span = _SpanIn(
        text="\n",
        font=a.spans[-1].font if a.spans else "",
        size=a.spans[-1].size if a.spans else 12.0,
        color_int=a.spans[-1].color_int if a.spans else 0,
        flags=a.spans[-1].flags if a.spans else 0,
        bbox=(bbox[0], a.bbox[3], bbox[2], a.bbox[3]),
    )
    merged_spans = a.spans + [bridge_span] + b.spans
    # Recompute alignment from the merged spans clustered into lines.
    # Each input block was single-line (Canva-style PDFs) so each
    # individually returned ``"left"`` regardless of the actual layout;
    # the merged result might be 5–10 lines that are visibly justified
    # or centered, which only the multi-line detector can spot.
    align = _detect_alignment_from_spans(bbox, merged_spans)
    return _BlockIn(
        bbox=bbox,
        spans=merged_spans,
        line_height=max(a.line_height, b.line_height),
        align=align,
        role=a.role,
        column_id=a.column_id,
        table_id=a.table_id,
        row_index=a.row_index,
        col_index=a.col_index,
    )


def _suppress_blocks_inside_figures(
    blocks: list[_BlockIn],
    figures: list[LayoutImage],
) -> list[_BlockIn]:
    """Drop text blocks whose bbox sits fully inside a detected figure.

    These are typically chart axis labels (e.g. "100", "200", "x-intercept")
    that PyMuPDF reports as standalone text but which only make sense as
    part of the figure they sit inside. Keeping them as independent
    editable blocks would produce misleading edit handles all over a chart
    and would orphan the labels when the user moves the figure.
    """
    if not figures:
        return blocks
    figure_rects = [fig.bbox for fig in figures]
    kept: list[_BlockIn] = []
    for block in blocks:
        if any(_bbox_inside(block.bbox, fr, slack=2.0) for fr in figure_rects):
            continue
        kept.append(block)
    return kept


def _bbox_inside(
    inner: tuple[float, float, float, float],
    outer: tuple[float, float, float, float],
    *,
    slack: float,
) -> bool:
    return (
        inner[0] >= outer[0] - slack
        and inner[1] >= outer[1] - slack
        and inner[2] <= outer[2] + slack
        and inner[3] <= outer[3] + slack
    )


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _safe_get_drawings(page: pymupdf.Page) -> list[dict]:
    try:
        return list(page.get_drawings())
    except Exception:
        return []


def _to_bbox(raw: object) -> tuple[float, float, float, float]:
    """Coerce any 4-iterable into a typed bbox tuple."""
    try:
        seq = list(raw)  # type: ignore[call-overload]
    except TypeError:
        return (0.0, 0.0, 0.0, 0.0)
    if len(seq) != 4:
        return (0.0, 0.0, 0.0, 0.0)
    return (float(seq[0]), float(seq[1]), float(seq[2]), float(seq[3]))


def _bbox_union(
    boxes: list[tuple[float, float, float, float]],
) -> tuple[float, float, float, float] | None:
    """Return the union of valid positive-area bboxes."""
    valid = [b for b in boxes if b[2] > b[0] and b[3] > b[1]]
    if not valid:
        return None
    return (
        min(b[0] for b in valid),
        min(b[1] for b in valid),
        max(b[2] for b in valid),
        max(b[3] for b in valid),
    )


def _to_point(raw: object) -> tuple[float, float] | None:
    """Coerce any 2-iterable into a typed point tuple."""
    try:
        seq = list(raw)  # type: ignore[call-overload]
    except TypeError:
        return None
    if len(seq) != 2:
        return None
    return (float(seq[0]), float(seq[1]))


def _detect_tables(
    page_num: int,
    blocks: list[_BlockIn],
    drawings: list[dict],
    width: float,
    height: float,
) -> list[TableHint]:
    """Detect tables via vector-line grids and tag matching cells.

    Strategy: collect horizontal and vertical line segments from the
    drawings list; if at least 2 horizontal + 2 vertical lines align in a
    rectangular grid, treat the bounding rect as a table. Any text block
    whose bbox center falls inside a grid cell becomes that cell's content
    and is tagged with the table id + row/col indices.
    """
    h_lines, v_lines = _collect_grid_lines(drawings)
    # A real table needs *internal* grid lines: at least 3 horizontals AND
    # 3 verticals (= 2x2 cells minimum). A single bordered rectangle (just
    # 2+2) trips the basic check but isn't a table — it's a callout box,
    # decorative panel, or page border.
    h_ys = sorted({_round1(y) for _, y, _, _ in h_lines})
    v_xs = sorted({_round1(x) for x, _, _, _ in v_lines})
    if len(h_ys) < 3 or len(v_xs) < 3:
        return []

    table_x0, table_x1 = v_xs[0], v_xs[-1]
    table_y0, table_y1 = h_ys[0], h_ys[-1]
    table_bbox = (table_x0, table_y0, table_x1, table_y1)
    rows = len(h_ys) - 1
    cols = len(v_xs) - 1

    table_id = _stable_hash(f"tbl:{page_num}", table_bbox)
    candidate_cells: list[tuple[_BlockIn, int, int]] = []
    for b in blocks:
        cx = (b.bbox[0] + b.bbox[2]) / 2
        cy = (b.bbox[1] + b.bbox[3]) / 2
        if not (table_x0 <= cx <= table_x1 and table_y0 <= cy <= table_y1):
            continue
        row = _bucket_index(cy, h_ys)
        col = _bucket_index(cx, v_xs)
        if row is None or col is None:
            continue
        candidate_cells.append((b, row, col))

    # Confirm the grid actually carries content in multiple rows AND
    # columns. We can't rely on bucketed-row indices alone — those bucket
    # by h_ys edges, which are too dense in PDFs with lots of horizontal
    # rules (signature underlines, etc.). Instead we group candidates by
    # *actual* y-overlap and require at least one such group to contain
    # cells at distinct x positions. That catches real tables (cells
    # truly side by side on a row) and rejects scatter-down-the-page
    # paragraphs whose only "shared row" is an artifact of bucketing.
    distinct_rows = {row for _, row, _ in candidate_cells}
    distinct_cols = {col for _, _, col in candidate_cells}
    if len(distinct_rows) < 2 or len(distinct_cols) < 2:
        return []
    if not _has_real_multi_cell_row(candidate_cells):
        return []

    for b, row, col in candidate_cells:
        b.role = "cell"
        b.table_id = table_id
        b.row_index = row
        b.col_index = col

    return [
        TableHint(
            id=table_id,
            page=page_num,
            bbox=table_bbox,
            bbox_norm=_normalize_bbox(table_bbox, width, height),
            rows=rows,
            cols=cols,
        )
    ]


def _collect_grid_lines(drawings: list[dict]) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    """Return (horizontals, verticals) as (x0, y0, x1, y1) tuples."""
    hs: list[tuple[float, float, float, float]] = []
    vs: list[tuple[float, float, float, float]] = []
    for d in drawings:
        for item in d.get("items", []):
            kind = item[0] if item else None
            if kind == "l":
                # Line: ("l", p1, p2)
                p1, p2 = item[1], item[2]
                x0, y0 = float(p1.x), float(p1.y)
                x1, y1 = float(p2.x), float(p2.y)
                if abs(y1 - y0) <= 0.5 and abs(x1 - x0) >= 5:
                    hs.append((min(x0, x1), (y0 + y1) / 2, max(x0, x1), (y0 + y1) / 2))
                elif abs(x1 - x0) <= 0.5 and abs(y1 - y0) >= 5:
                    vs.append(((x0 + x1) / 2, min(y0, y1), (x0 + x1) / 2, max(y0, y1)))
            elif kind == "re":
                # Rectangle: ("re", rect)
                r = item[1]
                x0, y0 = float(r.x0), float(r.y0)
                x1, y1 = float(r.x1), float(r.y1)
                # Treat thin rectangles as lines.
                if abs(y1 - y0) <= 1.0 and (x1 - x0) >= 5:
                    yc = (y0 + y1) / 2
                    hs.append((x0, yc, x1, yc))
                elif abs(x1 - x0) <= 1.0 and (y1 - y0) >= 5:
                    xc = (x0 + x1) / 2
                    vs.append((xc, y0, xc, y1))
                elif (x1 - x0) >= 5 and (y1 - y0) >= 5:
                    # A normal rectangle gets its 4 sides contributed.
                    hs.append((x0, y0, x1, y0))
                    hs.append((x0, y1, x1, y1))
                    vs.append((x0, y0, x0, y1))
                    vs.append((x1, y0, x1, y1))
    return hs, vs


def _has_real_multi_cell_row(
    candidate_cells: list[tuple[_BlockIn, int, int]],
) -> bool:
    """Return True iff some pair of candidates actually shares a row visually
    — i.e. their y-extents overlap by more than half the smaller block's
    height AND their x-extents are disjoint (so they sit side-by-side, not
    stacked). Two stacked paragraphs that happen to bucket into the same
    grid row don't count as a real shared row."""
    cells = [c[0] for c in candidate_cells]
    for i in range(len(cells)):
        ai = cells[i]
        ah = ai.bbox[3] - ai.bbox[1]
        if ah <= 0:
            continue
        for j in range(i + 1, len(cells)):
            bj = cells[j]
            bh = bj.bbox[3] - bj.bbox[1]
            if bh <= 0:
                continue
            y_overlap = min(ai.bbox[3], bj.bbox[3]) - max(ai.bbox[1], bj.bbox[1])
            if y_overlap <= 0.5 * min(ah, bh):
                continue
            # X-extents must not overlap — true table cells in a row sit
            # side-by-side; paragraphs that share a y-band would overlap
            # in x heavily (same column).
            x_overlap = min(ai.bbox[2], bj.bbox[2]) - max(ai.bbox[0], bj.bbox[0])
            min_w = min(ai.bbox[2] - ai.bbox[0], bj.bbox[2] - bj.bbox[0])
            if x_overlap < 0.2 * min_w:
                return True
    return False


def _bucket_index(value: float, edges: list[float]) -> int | None:
    """Return the cell index (0-based) ``value`` falls into for sorted ``edges``."""
    for i in range(len(edges) - 1):
        if edges[i] <= value <= edges[i + 1]:
            return i
    return None


def _round1(v: float) -> float:
    return round(v, 1)


# ---------------------------------------------------------------------------
# Columns
# ---------------------------------------------------------------------------


def _detect_columns(
    page_num: int,
    blocks: list[_BlockIn],
    width: float,
    height: float,
) -> list[ColumnHint]:
    """Find left-to-right text columns on a page.

    Heuristic: bucket block left-edges by 8pt resolution; if there are >=2
    distinct buckets that each span a meaningful chunk of vertical real
    estate, emit a column for each. Tables are excluded (their cells live
    inside a grid; columns shouldn't double-count them).
    """
    text_only = [b for b in blocks if b.table_id is None]
    if len(text_only) < 4:
        return []
    # Cluster by left x.
    lefts = sorted(b.bbox[0] for b in text_only)
    clusters: list[list[float]] = [[lefts[0]]]
    for x in lefts[1:]:
        if x - clusters[-1][-1] <= 16:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    # Need at least 2 clusters that each contain ≥3 blocks of the page.
    cluster_centers = [
        statistics.mean(c) for c in clusters if len(c) >= 3
    ]
    if len(cluster_centers) < 2:
        return []
    cluster_centers.sort()
    # Build a column bbox per cluster: union of member blocks.
    columns_blocks: list[list[_BlockIn]] = [[] for _ in cluster_centers]
    for b in text_only:
        # Closest cluster center.
        idx = min(range(len(cluster_centers)), key=lambda i: abs(b.bbox[0] - cluster_centers[i]))
        columns_blocks[idx].append(b)
    out: list[ColumnHint] = []
    for i, members in enumerate(columns_blocks):
        if len(members) < 3:
            continue
        x0 = min(b.bbox[0] for b in members)
        x1 = max(b.bbox[2] for b in members)
        y0 = min(b.bbox[1] for b in members)
        y1 = max(b.bbox[3] for b in members)
        bbox = (x0, y0, x1, y1)
        col_id = _stable_hash(f"col:{page_num}:{i}", bbox)
        for b in members:
            b.column_id = col_id
        out.append(
            ColumnHint(
                id=col_id,
                page=page_num,
                bbox=bbox,
                bbox_norm=_normalize_bbox(bbox, width, height),
                index=i,
            )
        )
    # Only declare columns when we actually got 2+ usable ones.
    return out if len(out) >= 2 else []


def _assign_columns(
    blocks: list[_BlockIn],
    columns: list[ColumnHint],
) -> None:
    """Belt-and-braces — make sure every block lying inside a column bbox
    carries that column id. _detect_columns assigned ids during clustering;
    this catches blocks added/touched after that step (e.g. cells)."""
    if not columns:
        return
    for b in blocks:
        if b.column_id is not None or b.table_id is not None:
            continue
        cx = (b.bbox[0] + b.bbox[2]) / 2
        for c in columns:
            if c.bbox[0] <= cx <= c.bbox[2]:
                b.column_id = c.id
                break


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------


def _classify_roles(blocks: list[_BlockIn], page_height: float) -> None:
    """Assign heading/header/footer/caption roles in-place.

    Cells (already tagged) are left alone. Heading detection uses the
    median text size of the page as a baseline — anything ≥1.4× and
    short (≤2 lines) is a heading.
    """
    if not blocks:
        return
    # Median size from non-cell blocks.
    sizes: list[float] = []
    for b in blocks:
        if b.role == "cell":
            continue
        sizes.extend(s.size for s in b.spans if s.size > 0)
    median_size = statistics.median(sizes) if sizes else 12.0
    # Page-level header/footer thresholds: 6% from top/bottom.
    header_band = page_height * 0.06
    footer_band = page_height * 0.94

    for b in blocks:
        if b.role == "cell":
            continue
        avg_size = (
            statistics.mean(s.size for s in b.spans if s.size > 0)
            if b.spans
            else median_size
        )
        n_lines = max(1, _line_count(b))
        if b.bbox[3] <= header_band:
            b.role = "header"
        elif b.bbox[1] >= footer_band:
            b.role = "footer"
        elif avg_size >= median_size * 1.4 and n_lines <= 2:
            b.role = "heading"
        elif avg_size <= median_size * 0.85 and n_lines <= 2 and len(_full_text(b)) <= 200:
            b.role = "caption"
        else:
            b.role = "paragraph"


def _line_count(b: _BlockIn) -> int:
    if b.line_height <= 0:
        return 1
    h = b.bbox[3] - b.bbox[1]
    return max(1, int(round(h / b.line_height)))


def _full_text(b: _BlockIn) -> str:
    return "".join(s.text for s in b.spans).strip()


# ---------------------------------------------------------------------------
# Block emit
# ---------------------------------------------------------------------------


# Common font name → CSS family fallback chain. Captures the families
# Acrobat tends to use; anything unknown falls back to a generic family
# guessed from the font name itself.
_KNOWN_FONT_MAP: dict[str, str] = {
    "Times": "'Times New Roman', Times, serif",
    "TimesNewRoman": "'Times New Roman', Times, serif",
    "Helvetica": "'Helvetica Neue', Helvetica, Arial, sans-serif",
    "Arial": "Arial, Helvetica, sans-serif",
    "OpenSauceOne": "'Open Sauce One', 'Open Sans', Arial, Helvetica, sans-serif",
    "Courier": "'Courier New', Courier, monospace",
    "Georgia": "Georgia, 'Times New Roman', serif",
    "Verdana": "Verdana, Geneva, sans-serif",
    "Calibri": "Calibri, Candara, Segoe, 'Segoe UI', Optima, Arial, sans-serif",
    "Cambria": "Cambria, Georgia, serif",
}


def _font_family_css(font: str, *, is_serif: bool = False, is_mono: bool = False) -> str:
    """Build a CSS font-family chain for an embedded PDF font.

    The output is composed so the editor's overlay can render legibly even
    when the embedded font isn't installed: prefer the original family by
    name, then fall back to the closest CSS-renderable family, ending in a
    *generic* matching the original's shape (sans/serif/mono) — never the
    blanket ``serif`` we used to emit for everything.
    """
    if not font:
        if is_mono:
            return "'Courier New', Courier, monospace"
        if is_serif:
            return "'Times New Roman', Times, serif"
        return "Helvetica, Arial, sans-serif"
    base = re.sub(r"^[A-Z]{6}\+", "", font)  # strip "ABCDEF+" subset prefix
    base = re.split(r"[-,]", base)[0]
    if base in _KNOWN_FONT_MAP:
        return _KNOWN_FONT_MAP[base]
    # Fuzzy match common roots.
    for key, val in _KNOWN_FONT_MAP.items():
        if key.lower() in base.lower():
            return val
    lower = base.lower()
    if is_mono or "mono" in lower or "courier" in lower or "code" in lower:
        return f"'{base}', 'Courier New', Courier, monospace"
    if is_serif or any(
        token in lower
        for token in ("serif", "times", "georgia", "garamond", "baskerville", "caslon")
    ):
        return f"'{base}', 'Times New Roman', Times, serif"
    # Default: sans-serif. Most modern PDF fonts (Aktiv Grotesk, Source Sans,
    # Roboto, Lato …) are sans-serif and don't include the word "Sans" in
    # their PostScript name, so we land here for them and produce a tail that
    # at least falls back to a sans family rather than Times.
    return f"'{base}', Helvetica, Arial, sans-serif"


def _color_to_hex(color_int: int) -> str:
    color_int &= 0xFFFFFF
    return f"#{color_int:06x}"


def _flags_to_bold_italic(flags: int, font: str) -> tuple[bool, bool]:
    # PyMuPDF span flags: bit 1 = italic, bit 4 = bold, bit 0 = superscript.
    bold = bool(flags & 16) or "bold" in font.lower() or "black" in font.lower()
    italic = bool(flags & 2) or "italic" in font.lower() or "oblique" in font.lower()
    return bold, italic


# Common PostScript weight tokens → CSS font-weight numbers. We scan the
# *un-prefixed, un-suffixed* font name with these in order — first match
# wins. The order is deliberately: heaviest specifics first (Black/Heavy)
# so "ExtraBold" doesn't get caught by the "Bold" pattern, and lightest
# specifics first ("ExtraLight" / "UltraLight") for the same reason.
_WEIGHT_TOKENS: list[tuple[str, int]] = [
    ("extralight", 200),
    ("ultralight", 200),
    ("thin", 100),
    ("hairline", 100),
    ("light", 300),
    ("book", 400),
    ("regular", 400),
    ("normal", 400),
    ("roman", 400),
    ("medium", 500),
    ("demibold", 600),
    ("semibold", 600),
    ("extrabold", 800),
    ("ultrabold", 800),
    ("heavy", 900),
    ("black", 900),
    ("bold", 700),
]


def _font_weight(flags: int, font: str) -> int:
    """Return a CSS font-weight (100–900) inferred from the embedded font.

    PyMuPDF's flags bit 4 is "bold" — but doesn't distinguish 600 from 900,
    and is silently false for explicit Light/Medium fonts. We scan the
    PostScript name for weight tokens (Light/Medium/Black/etc.) and only
    fall back to bold-flag heuristics when no token is found.
    """
    lower = font.lower()
    # Strip subset prefix and any trailing "MT"/"PSMT" so the tokens land
    # against a clean stem.
    cleaned = re.sub(r"^[a-z]{6}\+", "", lower)
    cleaned = cleaned.rstrip("0123456789")
    for token, weight in _WEIGHT_TOKENS:
        if token in cleaned:
            return weight
    return 700 if bool(flags & 16) else 400


def _flags_to_family_shape(flags: int, font: str) -> tuple[bool, bool]:
    """Return (is_serif, is_mono) for the editor's fallback chain.

    PyMuPDF's flag layout: bit 2 = serif, bit 3 = mono. These are advisory
    only — many embedded fonts ship with all flag bits zero — so we cross-
    reference with the font name as a backup signal. Mono wins over serif
    when both match (Courier-Bold-Oblique would otherwise read as serif).
    """
    lower = font.lower()
    is_mono = bool(flags & 8) or any(
        token in lower for token in ("mono", "courier", "consolas", "menlo", "code")
    )
    if is_mono:
        return False, True
    if any(
        token in lower
        for token in (
            "arial",
            "avenir",
            "grotesk",
            "helvetica",
            "inter",
            "opensans",
            "opensauce",
            "sauce",
            "sans",
            "segoe",
        )
    ):
        return False, False
    is_serif = bool(flags & 4) or any(
        token in lower
        for token in ("serif", "times", "georgia", "garamond", "baskerville", "caladea", "cambria")
    )
    return is_serif, False


FontLookup = dict[str, tuple[int, str]]
"""Map font name → (xref, extension). Multiple keys can point at the same
xref because PyMuPDF reports a font under both its base PostScript name
("MinionPro-Regular") and any subset prefix ("ABCDEF+MinionPro-Regular")."""


def _build_font_lookup(page: pymupdf.Page) -> FontLookup:
    """Collect every embedded font on a page, keyed by all the names a span
    might use to refer to it.

    PyMuPDF's ``page.get_fonts()`` returns 6-tuples
    ``(xref, ext, type, basefont, name, encoding)`` for every font resource
    referenced by the page's content stream. We map each variant of the
    basefont name (with and without the per-document subset prefix
    ``ABCDEF+``) to the same ``(xref, ext)`` so the span-side lookup hits
    on whichever form ``page.get_text("dict")`` reports.
    """
    out: FontLookup = {}
    try:
        fonts = page.get_fonts(full=False)
    except Exception:
        return out
    for entry in fonts or []:
        if not entry or len(entry) < 5:
            continue
        try:
            xref = int(entry[0])
        except (TypeError, ValueError):
            continue
        ext = (entry[1] or "").lower() if len(entry) > 1 else ""
        basefont = (entry[3] or "") if len(entry) > 3 else ""
        name = (entry[4] or "") if len(entry) > 4 else ""
        if xref <= 0:
            continue
        for key in {basefont, name}:
            if not key:
                continue
            out.setdefault(key, (xref, ext))
            # Also index under the subset-stripped form so lookups by either
            # the PDF-internal name ("ABCDEF+OpenSans-Light") or the bare
            # PostScript name ("OpenSans-Light") both resolve.
            stripped = re.sub(r"^[A-Z]{6}\+", "", key)
            if stripped != key:
                out.setdefault(stripped, (xref, ext))
    return out


def _to_layout_block(
    b: _BlockIn,
    page_num: int,
    width: float,
    height: float,
    font_lookup: FontLookup,
) -> LayoutBlock:
    spans_out: list[LayoutSpan] = []
    for sp in b.spans:
        bold, italic = _flags_to_bold_italic(sp.flags, sp.font)
        is_serif, is_mono = _flags_to_family_shape(sp.flags, sp.font)
        weight = _font_weight(sp.flags, sp.font)
        font_xref, font_format = font_lookup.get(sp.font, (0, ""))
        if font_xref == 0 and sp.font:
            # Span font may include the subset prefix while the resource
            # was indexed under both forms; fall through to the stripped
            # form explicitly to avoid a miss when the dict only carried
            # the prefixed variant.
            stripped = re.sub(r"^[A-Z]{6}\+", "", sp.font)
            if stripped != sp.font:
                font_xref, font_format = font_lookup.get(stripped, (0, ""))
        spans_out.append(
            LayoutSpan(
                text=sp.text,
                font=sp.font,
                font_family_css=_font_family_css(sp.font, is_serif=is_serif, is_mono=is_mono),
                size=sp.size,
                color=_color_to_hex(sp.color_int),
                bold=bold,
                italic=italic,
                weight=weight,
                is_serif=is_serif,
                is_mono=is_mono,
                font_xref=font_xref,
                font_format=font_format,
                bbox=sp.bbox,
                chars=[
                    LayoutChar(c=ch.c, bbox=ch.bbox, origin=ch.origin)
                    for ch in sp.chars
                ],
            )
        )
    bbox_norm = _normalize_bbox(b.bbox, width, height)
    block_id = _stable_hash(f"blk:{page_num}:{b.role}", b.bbox)
    return LayoutBlock(
        id=block_id,
        page=page_num,
        role=b.role,
        bbox=b.bbox,
        bbox_norm=bbox_norm,
        spans=spans_out,
        content_html=b.content_html,
        align=b.align,
        line_height=b.line_height,
        column_id=b.column_id,
        table_id=b.table_id,
        row_index=b.row_index,
        col_index=b.col_index,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_bbox(
    bbox: tuple[float, float, float, float],
    width: float,
    height: float,
) -> tuple[float, float, float, float]:
    if width <= 0 or height <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    x0, y0, x1, y1 = bbox
    return (
        max(0.0, min(1.0, x0 / width)),
        max(0.0, min(1.0, y0 / height)),
        max(0.0, min(1.0, x1 / width)),
        max(0.0, min(1.0, y1 / height)),
    )


def _stable_hash(prefix: str, bbox: tuple[float, float, float, float]) -> str:
    qx0, qy0, qx1, qy1 = (round(v / _QUANT) for v in bbox)
    seed = f"{prefix}:{qx0}:{qy0}:{qx1}:{qy1}"
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


__all__ = [
    "CURRENT_LAYOUT_VERSION",
    "analyze_pdf",
    "analyze_pdf_page",
]
