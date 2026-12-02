"""Server-side equivalents of the PDFs the UI builds in the browser with pdf-lib.

The frontend (``frontend/lib/pdf/ensurePdfBlob.ts``) generates these documents
client-side and uploads the bytes; the backend only stores them. An MCP tool has
no browser, so the same documents are produced here with PyMuPDF using the same
geometry: A4 portrait (595.28 x 841.89 pt), 48 pt margin, Helvetica 11 pt.
"""

from __future__ import annotations

import pymupdf

PAGE_WIDTH = 595.28
PAGE_HEIGHT = 841.89
PAGE_MARGIN = 48
FONT_SIZE = 11
LINE_HEIGHT = 14


def sanitize_win_ansi(text: str) -> str:
    """Replace anything outside printable ASCII with ``?`` (as the UI does)."""
    return "".join(ch if 0x20 <= ord(ch) <= 0x7E else "?" for ch in text)


def _save(doc: pymupdf.Document) -> bytes:
    try:
        return doc.tobytes(garbage=0, deflate=True)
    finally:
        doc.close()


def blank_pdf() -> bytes:
    """One blank A4 page (``createBlankPdfBlob``)."""
    doc = pymupdf.open()
    doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    return _save(doc)


def web_page_pdf(url: str) -> bytes:
    """One A4 page with the URL as a header line (``createWebPagePdfBlob``).

    The UI does not fetch the remote page either: it writes the URL as text so
    the entry has real PDF bytes.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.insert_text(
        pymupdf.Point(PAGE_MARGIN, PAGE_MARGIN),
        sanitize_win_ansi(url),
        fontsize=FONT_SIZE,
        fontname="helv",
        color=(0.1, 0.1, 0.1),
    )
    return _save(doc)


def wrap_text_lines(text: str) -> list[str]:
    """Word-wrap ``text`` to the printable width, like the UI's ``textToPdf``."""
    max_width = PAGE_WIDTH - 2 * PAGE_MARGIN
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        para = sanitize_win_ansi(raw)
        if para == "":
            lines.append("")
            continue
        line = ""
        for word in para.split():
            tentative = f"{line} {word}" if line else word
            width = pymupdf.get_text_length(tentative, fontname="helv", fontsize=FONT_SIZE)
            if width > max_width and line:
                lines.append(line)
                line = word
            else:
                line = tentative
        if line:
            lines.append(line)
    return lines


def text_pdf(text: str) -> bytes:
    """Plain text rendered onto A4 pages (``textToPdf``)."""
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    baseline = float(PAGE_MARGIN)  # distance from the top of the page
    for line in wrap_text_lines(text):
        if baseline > PAGE_HEIGHT - PAGE_MARGIN:
            page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            baseline = float(PAGE_MARGIN)
        if line:
            page.insert_text(
                pymupdf.Point(PAGE_MARGIN, baseline),
                line,
                fontsize=FONT_SIZE,
                fontname="helv",
                color=(0, 0, 0),
            )
        baseline += LINE_HEIGHT
    return _save(doc)


def image_pdf(image_bytes: bytes) -> bytes:
    """An image centred on one A4 page without upscaling (``imageToPdf``).

    Raises ``ValueError`` when the bytes are not an image PyMuPDF can decode.
    The UI additionally overlays invisible OCR text (tesseract.js); that layer is
    best-effort there and is not produced here.
    """
    try:
        pix = pymupdf.Pixmap(image_bytes)
    except Exception as exc:  # PyMuPDF raises several unrelated types
        raise ValueError(f"not a decodable image ({exc})") from exc
    width, height = pix.width, pix.height
    if width <= 0 or height <= 0:
        raise ValueError("image has no pixels")
    max_w = PAGE_WIDTH - 2 * PAGE_MARGIN
    max_h = PAGE_HEIGHT - 2 * PAGE_MARGIN
    scale = min(max_w / width, max_h / height, 1.0)
    draw_w, draw_h = width * scale, height * scale
    x0 = (PAGE_WIDTH - draw_w) / 2
    y0 = (PAGE_HEIGHT - draw_h) / 2
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.insert_image(pymupdf.Rect(x0, y0, x0 + draw_w, y0 + draw_h), pixmap=pix)
    return _save(doc)


# The SignatureDialog's Draw tab: a transparent canvas, 2.4 px round "#0f0f0f" strokes,
# exported with canvas.toDataURL("image/png").
SIGNATURE_CANVAS = (600, 200)
SIGNATURE_STROKE_WIDTH = 2.4
SIGNATURE_STROKE_COLOR = (15 / 255, 15 / 255, 15 / 255)


def strokes_png(strokes: list[list[tuple[float, float]]]) -> bytes:
    """Render pen strokes the way the Draw tab's canvas does and return PNG bytes.

    ``strokes`` is a list of strokes; each stroke is a list of ``(x, y)`` points given
    as fractions (0..1) of the canvas, origin top-left. The background stays
    transparent, as on the UI's canvas.
    """
    width, height = SIGNATURE_CANVAS
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=width, height=height)
        shape = page.new_shape()
        for stroke in strokes:
            points = [pymupdf.Point(x * width, y * height) for x, y in stroke]
            shape.draw_polyline(points)
            shape.finish(
                color=SIGNATURE_STROKE_COLOR,
                width=SIGNATURE_STROKE_WIDTH,
                lineCap=1,
                lineJoin=1,
                closePath=False,
            )
        shape.commit()
        return page.get_pixmap(alpha=True).tobytes("png")
    finally:
        doc.close()


def page_count(pdf_bytes: bytes) -> int:
    """Number of pages in a PDF, or raise ``ValueError`` if unreadable."""
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            return doc.page_count
    except Exception as exc:
        raise ValueError(f"could not read PDF ({exc})") from exc
