"""Read what a stored file shows: its text in reading order, and its pages as images.

The Viewer draws a document from the bytes of ``GET /api/files/{id}/content``.
The helpers here work on those same bytes with PyMuPDF, so what a tool returns
is what is on the page, including for files whose declared type is wrong.

* ``sniff``             - what the bytes really are (PDF, PNG, JPEG, ...).
* ``open_document``     - a PDF, or an image file as a one-page document.
* ``page_text``         - a page's text, either as visual rows (table cells of a
  row on one line, separated by tabs) or block by block.
* ``render_page_png``   - a page as a PNG at a given resolution.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

import pymupdf

TextLayout = Literal["rows", "blocks"]

_MAGIC: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", "pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpeg", "image/jpeg"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
    (b"BM", "bmp", "image/bmp"),
    (b"II*\x00", "tiff", "image/tiff"),
    (b"MM\x00*", "tiff", "image/tiff"),
)
IMAGE_KINDS = {"png", "jpeg", "gif", "bmp", "tiff", "webp"}

# A rendered page is capped so one tool result stays a reasonable size.
MAX_RENDER_PIXELS = 6_000_000


def sniff(data: bytes) -> tuple[str, str]:
    """``(kind, mime)`` from the leading bytes; ``("other", "application/octet-stream")`` if unknown."""
    head = data[:16]
    # A PDF header may be preceded by a few junk bytes; readers accept that.
    if b"%PDF-" in data[:1024]:
        return "pdf", "application/pdf"
    for magic, kind, mime in _MAGIC:
        if head.startswith(magic):
            return kind, mime
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp", "image/webp"
    return "other", "application/octet-stream"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def open_document(data: bytes) -> tuple[pymupdf.Document, str]:
    """Open stored bytes as a document. Returns ``(document, kind)``.

    ``kind`` is ``"pdf"`` or an image kind; an image opens as a one-page document.
    Raises ``ValueError`` when the bytes are neither a PDF nor an image PyMuPDF can decode.
    """
    kind, _ = sniff(data)
    if kind == "other":
        raise ValueError("the stored bytes are neither a PDF nor an image")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf" if kind == "pdf" else kind)
    except Exception as exc:  # PyMuPDF raises several unrelated types
        raise ValueError(f"the stored bytes could not be read as {kind.upper()} ({exc})") from exc
    if doc.page_count < 1:
        doc.close()
        raise ValueError("the document has no pages")
    return doc, kind


@dataclass
class Replacement:
    """A saved text edit: the block's box on the page (PDF points) and its new text."""

    bbox: tuple[float, float, float, float]
    text: str


@dataclass
class _Fragment:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block: object

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return max(1.0, self.y1 - self.y0)


def _fragments(page: pymupdf.Page, replacements: list[Replacement]) -> list[_Fragment]:
    """Line fragments of the page in display coordinates, with saved edits applied.

    Words lying inside an edited block's box are dropped and the edit's text is put in
    their place, one fragment per line of the edit, spread over the box top to bottom.
    """
    matrix = page.rotation_matrix
    boxes = [pymupdf.Rect(r.bbox) for r in replacements]

    def inside_edit(rect: pymupdf.Rect) -> bool:
        cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
        return any(b.x0 - 1 <= cx <= b.x1 + 1 and b.y0 - 1 <= cy <= b.y1 + 1 for b in boxes)

    lines: dict[tuple[int, int], list[tuple[pymupdf.Rect, int, str]]] = {}
    for x0, y0, x1, y1, word, block_no, line_no, word_no in page.get_text("words"):
        rect = pymupdf.Rect(x0, y0, x1, y1)
        if boxes and inside_edit(rect):
            continue
        lines.setdefault((block_no, line_no), []).append((rect * matrix, word_no, word))

    fragments: list[_Fragment] = []
    for (block_no, _), words in lines.items():
        words.sort(key=lambda item: item[1])
        fragments.append(
            _Fragment(
                x0=min(w[0].x0 for w in words),
                y0=min(w[0].y0 for w in words),
                x1=max(w[0].x1 for w in words),
                y1=max(w[0].y1 for w in words),
                text=" ".join(w[2] for w in words),
                block=block_no,
            )
        )
    for index, replacement in enumerate(replacements):
        box = pymupdf.Rect(replacement.bbox) * matrix
        box.normalize()
        edit_lines = replacement.text.split("\n")
        step = box.height / max(1, len(edit_lines))
        for n, line in enumerate(edit_lines):
            if not line.strip():
                continue
            fragments.append(
                _Fragment(
                    x0=box.x0,
                    y0=box.y0 + n * step,
                    x1=box.x1,
                    y1=box.y0 + (n + 1) * step,
                    text=" ".join(line.split()),
                    block=("edit", index),
                )
            )
    return fragments


def _rows_text(fragments: list[_Fragment]) -> str:
    """One line per visual row; fragments side by side are joined left to right."""
    out: list[str] = []
    for row in _rows(fragments):
        row.sort(key=lambda f: f.x0)
        text = row[0].text
        for previous, current in zip(row, row[1:]):
            gap = current.x0 - previous.x1
            # A normal word gap keeps the words together; anything wider is a column gap.
            text += (" " if gap < 0.5 * min(previous.height, current.height) else "\t") + current.text
        out.append(text)
    return "\n".join(out)


def _blocks_text(fragments: list[_Fragment]) -> str:
    """Text block by block (top to bottom, then left to right), blocks separated by a blank line."""
    blocks: dict[object, list[_Fragment]] = {}
    for fragment in fragments:
        blocks.setdefault(fragment.block, []).append(fragment)
    ordered = sorted(
        blocks.values(),
        key=lambda items: (round(min(f.y0 for f in items)), min(f.x0 for f in items)),
    )
    return "\n\n".join(_rows_text(items) for items in ordered)


def page_text(
    page: pymupdf.Page,
    layout: TextLayout = "rows",
    replacements: list[Replacement] | None = None,
) -> str:
    """The text a page shows, with saved text edits applied in place."""
    fragments = _fragments(page, replacements or [])
    if not fragments:
        return ""
    return _rows_text(fragments) if layout == "rows" else _blocks_text(fragments)


def text_under_rects(page: pymupdf.Page, rects: list[dict[str, float]]) -> str:
    """The words a text markup covers.

    ``rects`` are the annotation's rectangles as fractions of the displayed page
    (``x``, ``y``, ``w``, ``h`` from the top-left). A word counts when its centre lies in
    one of them; words come back in reading order, one line of text per rectangle row.
    """
    width, height = page.rect.width, page.rect.height
    boxes = []
    for rect in rects:
        try:
            x0, y0 = float(rect["x"]) * width, float(rect["y"]) * height
            x1, y1 = x0 + float(rect["w"]) * width, y0 + float(rect["h"]) * height
        except (KeyError, TypeError, ValueError):
            continue
        boxes.append((min(x0, x1) - 1, min(y0, y1) - 1, max(x0, x1) + 1, max(y0, y1) + 1))
    if not boxes:
        return ""
    matrix = page.rotation_matrix
    hits: list[_Fragment] = []
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        rect = pymupdf.Rect(x0, y0, x1, y1) * matrix
        cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
        if any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes):
            hits.append(_Fragment(rect.x0, rect.y0, rect.x1, rect.y1, word, None))
    return _rows_text(hits) if hits else ""


def _rows(fragments: list[_Fragment]) -> list[list[_Fragment]]:
    ordered = sorted(fragments, key=lambda f: (f.cy, f.x0))
    rows: list[list[_Fragment]] = []
    for fragment in ordered:
        if rows:
            anchor = rows[-1][0]
            if abs(fragment.cy - anchor.cy) <= max(2.0, 0.35 * min(fragment.height, anchor.height)):
                rows[-1].append(fragment)
                continue
        rows.append([fragment])
    return rows


def line_at(page: pymupdf.Page, y: float, h: float) -> str:
    """The document's text on the line where an element placed at ``y`` (height ``h``, both page
    fractions from the top) sits: the row of text whose middle falls inside the element's
    vertical extent, or failing that the nearest row within half a line. Empty in blank space."""
    fragments = _fragments(page, [])
    if not fragments:
        return ""
    top, bottom = y * page.rect.height, (y + h) * page.rect.height
    middle = (top + bottom) / 2
    best: tuple[float, list[_Fragment]] | None = None
    for row in _rows(fragments):
        cy = sum(f.cy for f in row) / len(row)
        slack = 0.5 * max(f.height for f in row)
        if top - slack <= cy <= bottom + slack:
            distance = abs(cy - middle)
            if best is None or distance < best[0]:
                best = (distance, row)
    return _rows_text(best[1]) if best else ""


def page_image_count(page: pymupdf.Page) -> int:
    try:
        return len(page.get_images(full=True))
    except Exception:
        return 0


def render_page_png(page: pymupdf.Page, dpi: int) -> tuple[bytes, int, int, int]:
    """Render a page to PNG. Returns ``(png, width, height, dpi_used)``.

    The resolution is lowered when the page would exceed ``MAX_RENDER_PIXELS``.
    """
    rect = page.rect
    scale = dpi / 72.0
    pixels = rect.width * scale * rect.height * scale
    if pixels > MAX_RENDER_PIXELS:
        scale *= (MAX_RENDER_PIXELS / pixels) ** 0.5
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=True)
    return pix.tobytes("png"), pix.width, pix.height, int(round(scale * 72))
