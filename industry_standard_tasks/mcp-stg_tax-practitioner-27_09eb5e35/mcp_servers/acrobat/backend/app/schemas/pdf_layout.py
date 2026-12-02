"""Schemas for the PDF layout analysis pipeline.

The layout API exposes a structured, role-tagged view of a PDF that lets the
frontend stop deriving block geometry from PDF.js text items. Each page
returns a ``PageLayout`` with text blocks (paragraph / heading / cell /
etc.) plus image regions; spans inside a block carry real font names,
sizes and colors so the in-place editor can match the original look.

The wire format intentionally mirrors what ``pymupdf.Page.get_text("dict")``
returns (block / line / span hierarchy) but normalized into our coordinate
conventions: bboxes are post-rotation, in PDF user-space, with a parallel
``bboxNorm`` 0..1 form for the frontend's coordinate-agnostic rendering.

We use a model-level ``alias_generator`` to expose camelCase on the wire
while keeping snake_case internally (cleaner Python, makes mypy happy with
direct constructor calls).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BlockRole = Literal[
    "paragraph",
    "heading",
    "cell",
    "caption",
    "footer",
    "header",
]

Align = Literal["left", "center", "right", "justify"]


def _to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


class _LayoutBase(BaseModel):
    """Shared model config — camelCase on the wire, snake_case in Python."""

    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
    )


class LayoutChar(_LayoutBase):
    """One glyph/character positioned by the PDF text extraction layer."""

    c: str
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float] | None = None


class LayoutSpan(_LayoutBase):
    """A single styled text run inside a block."""

    text: str
    font: str
    font_family_css: str
    size: float
    color: str
    bold: bool
    italic: bool
    # CSS font-weight inferred from the embedded font name (Light=300,
    # Regular=400, Medium=500, Bold=700, Black=900). Without this the
    # editor renders OpenSans-Light at weight 400 (Regular), which makes
    # every glyph look heavier than the rasterized canvas underneath.
    weight: int = 400
    # PyMuPDF flags bit 2 / bit 3 — surfaced separately so the editor's
    # font-fallback chain can pick a sans/serif/mono Google Font when the
    # named match fails. Default false for older clients/responses.
    is_serif: bool = False
    is_mono: bool = False
    # PDF object id of the embedded font binary (when one exists and is
    # browser-renderable). 0 means "no extractable font" — the editor
    # falls back to its Google Fonts substitution chain. Surfacing this
    # lets the frontend @font-face the actual embedded glyphs so the
    # overlay renders pixel-identical to the rasterized canvas.
    font_xref: int = 0
    # Format hint mirroring what the /fonts/{xref} endpoint will return —
    # "ttf"/"otf"/"woff"/"woff2" mean the binary is browser-loadable;
    # anything else (Type 1, raw CFF) signals that the frontend should
    # skip @font-face entirely and rely on substitution.
    font_format: str = ""
    bbox: tuple[float, float, float, float]
    # Per-character geometry from PyMuPDF's rawdict extraction. This is
    # what lets the frontend place the caret from the PDF's own glyph
    # positions instead of relying on browser font fallback metrics.
    chars: list[LayoutChar] = Field(default_factory=list)


class LayoutBlock(_LayoutBase):
    """One editable text region on a page."""

    id: str
    page: int
    role: BlockRole
    bbox: tuple[float, float, float, float]
    bbox_norm: tuple[float, float, float, float]
    spans: list[LayoutSpan]
    # Sanitized inline HTML seeded from PyMuPDF's page.get_text("html").
    # Carries per-run emphasis (<b>/<i>/<u>) without turning the whole PDF
    # into HTML, so the frontend can paint rich contentEditable blocks while
    # the rebake still edits the original PDF in place.
    content_html: str | None = None
    align: Align
    line_height: float
    column_id: str | None = None
    table_id: str | None = None
    row_index: int | None = None
    col_index: int | None = None


class LayoutImage(_LayoutBase):
    """An embedded image / figure we expose to the editor.

    ``kind`` distinguishes raster images (true PDF image XObjects with a
    valid ``xref``) from "figures" — clustered vector-drawing regions
    (charts, diagrams) that have no single xref but are still treated as
    movable units in the editor. Figures rebake by rasterizing the page
    region at export time.
    """

    id: str
    page: int
    bbox: tuple[float, float, float, float]
    bbox_norm: tuple[float, float, float, float]
    rotation: Literal[0, 90, 180, 270] = 0
    xref: int
    xref_hash: str
    kind: Literal["raster", "figure"] = "raster"


class ColumnHint(_LayoutBase):
    """A detected column on a page."""

    id: str
    page: int
    bbox: tuple[float, float, float, float]
    bbox_norm: tuple[float, float, float, float]
    index: int


class TableHint(_LayoutBase):
    """A detected table — cells are individual blocks tagged with ``table_id``."""

    id: str
    page: int
    bbox: tuple[float, float, float, float]
    bbox_norm: tuple[float, float, float, float]
    rows: int
    cols: int


class PageLayout(_LayoutBase):
    """All layout data for one page."""

    page: int
    width: float
    height: float
    rotation: Literal[0, 90, 180, 270]
    blocks: list[LayoutBlock]
    images: list[LayoutImage]
    columns: list[ColumnHint]
    tables: list[TableHint]


class LayoutResponse(_LayoutBase):
    """The full layout for a file, or a single requested page."""

    file_id: str
    version: int
    page_count: int
    pages: list[PageLayout]
