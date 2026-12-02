"""PDF annotations: highlight / underline / strikethrough, shapes, freehand, text boxes, form marks.

The Viewer keeps a file's annotations as one array and saves the whole array with
``PUT /api/files/{id}/annotations`` (debounced 600 ms). These tools do the same:
read the current array, append / change one entry shaped exactly like the
frontend's ``Annotation`` type (``frontend/lib/annotations/AnnotationsContext.tsx``),
and PUT the array back.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from acrobat_mcp import layout as layout_lib
from acrobat_mcp import pdfread
from acrobat_mcp.client import BackendClient, BackendError, backend
from acrobat_mcp.tools._common import (
    ToolFailure,
    app_now,
    js_iso,
    new_uuid,
    path_id,
    read_only,
    require_page,
    require_pdf,
    require_unit,
    write,
)

# Toolbar defaults (AnnotationsProvider / AnnotationLayer).
DEFAULT_COLOR = "#fcf485"
DEFAULT_OPACITY = 0.6
DRAW_STROKE_DEFAULT = 2
FORM_FILL_DEFAULT_FONT = 14
FORM_FILL_DEFAULT_SIZE = 0.022
TEXT_MARKUP_KINDS = ("highlight", "underline", "strikethrough")

FileId = Annotated[str, Field(description="Id of a PDF file from list_files.")]
Page = Annotated[
    int, Field(ge=1, description="1-based page number; must exist in the PDF (get_file reports page_count).")
]
Color = Annotated[
    str | None,
    Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Hex colour like '#ffd84a'. Default is the toolbar's pale yellow '#fcf485'."),
]
Opacity = Annotated[float | None, Field(ge=0, le=1, description="Opacity 0..1. Default 0.6.")]


class Rect(BaseModel):
    """A rectangle in page fractions (0..1), origin at the page's top-left."""

    x: float = Field(description="Left edge, 0..1 of page width.")
    y: float = Field(description="Top edge, 0..1 of page height.")
    w: float = Field(description="Width, 0..1 of page width.")
    h: float = Field(description="Height, 0..1 of page height.")


class Point(BaseModel):
    """A point in page fractions (0..1), origin at the page's top-left."""

    x: float
    y: float


async def _load(client: BackendClient, file_id: str) -> list[dict[str, Any]]:
    data = await client.get(f"/api/files/{path_id(file_id, 'File')}/annotations")
    return [_strip_nulls(a) for a in data.get("annotations", [])]


def _strip_nulls(annotation: dict[str, Any]) -> dict[str, Any]:
    """Drop the backend-only snake_case placeholders so a round-trip stays UI-shaped."""
    return {k: v for k, v in annotation.items() if v is not None}


async def _save(client: BackendClient, file_id: str, annotations: list[dict[str, Any]]) -> dict[str, Any]:
    return await client.request(
        "PUT", f"/api/files/{path_id(file_id, 'File')}/annotations", json={"annotations": annotations}
    )


async def _append(file_id: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    client = backend()
    meta = await require_pdf(client, file_id, "Annotating")
    # An annotation can only be drawn on a page the Viewer shows: reject pages past the end.
    for page in sorted({int(entry["page"]) for entry in entries}):
        await require_page(client, file_id, page, meta)
    stamp = js_iso(await app_now(client))
    current = await _load(client, file_id)
    added = []
    for entry in entries:
        full = {**entry, "id": new_uuid(), "created_at": stamp}
        current.append(full)
        added.append(full)
    saved = await _save(client, file_id, current)
    return {
        "file_id": file_id,
        "added": added,
        "annotation_count": len(saved.get("annotations", [])),
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get PDF Annotations"))
    async def get_pdf_annotations(
        file_id: Annotated[
            str, Field(description="Id of a PDF from list_files or list_shared_with_me_files (file_id).")
        ],
    ) -> dict[str, Any]:
        """List the annotations saved on a file: highlights, underlines, strikethroughs, shapes,
        freehand drawings, text boxes (notes written on the page) and form marks.

        Each has id, kind, page, color, rects (page fractions from the top-left), created_at and
        kind-specific fields: 'text' for a text box, points, stroke width, font size. A highlight,
        underline or strikethrough also carries 'marked_text': the words of the document it
        covers, so you can tell what was marked without looking at the page."""
        client = backend()
        annotations = await _load(client, file_id)
        markups = [a for a in annotations if a.get("kind") in TEXT_MARKUP_KINDS and a.get("rects")]
        if markups:
            try:
                content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
                doc, kind = pdfread.open_document(content)
            except (BackendError, ValueError):
                doc, kind = None, ""
            if doc is not None:
                try:
                    if kind == "pdf":
                        for annotation in markups:
                            number = int(annotation.get("page") or 0)
                            if 1 <= number <= doc.page_count:
                                annotation["marked_text"] = pdfread.text_under_rects(
                                    doc[number - 1], annotation["rects"]
                                )
                finally:
                    doc.close()
        return {"file_id": file_id, "annotation_count": len(annotations), "annotations": annotations}

    @mcp.tool(annotations=write("Add Text Markup Annotation", destructive=False))
    async def add_text_markup_annotation(
        file_id: FileId,
        kind: Annotated[
            Literal["highlight", "underline", "strikethrough"],
            Field(description="Markup type from the Viewer's Highlight tool menu."),
        ],
        page: Page,
        text: Annotated[
            str | None,
            Field(description="The text on that page to mark up. The tool finds where it is drawn."),
        ] = None,
        occurrence: Annotated[
            int, Field(ge=1, description="Which match of 'text' on the page to mark (1 = first).")
        ] = 1,
        rects: Annotated[
            list[Rect] | None,
            Field(description="Alternative to 'text': explicit rectangles in page fractions, one per line."),
        ] = None,
        color: Color = None,
        opacity: Opacity = None,
    ) -> dict[str, Any]:
        """Highlight, underline or strike through text on a PDF page (Viewer floating toolbar >
        Highlight / Underline / Strikethrough, then drag over text).

        Give either 'text' (preferred; words of one line or cell, as returned by get_pdf_text) or
        explicit 'rects'. The annotation is appended to the file's annotations. Fails if the
        text is not found on that page. Only PDFs can be annotated.
        """
        if (text is None) == (rects is None):
            raise ToolFailure("Provide exactly one of 'text' or 'rects'.")
        client = backend()
        if text is not None:
            if not text.strip():
                raise ToolFailure("'text' cannot be blank.")
            await require_pdf(client, file_id, "Annotating")
            layout = await client.get(f"/api/files/{path_id(file_id, 'File')}/layout", page=page)
            page_layout = layout_lib.get_page(layout, page)
            if page_layout is None:
                raise ToolFailure(f"Page {page} does not exist in this PDF.")
            found = layout_lib.find_text_rects(page_layout, text)
            if not found:
                raise ToolFailure(
                    f"The text {text!r} was not found on page {page} as one run of text. Use get_pdf_text to "
                    "read the page; words it shows separated by a tab sit in different cells, so mark one "
                    "cell at a time (or pass 'rects')."
                )
            if occurrence > len(found):
                raise ToolFailure(
                    f"'occurrence' is {occurrence} but the text appears only {len(found)} time(s) on page {page}."
                )
            rect_dicts = found[occurrence - 1]
        else:
            if not rects:
                raise ToolFailure("'rects' cannot be empty.")
            rect_dicts = [r.model_dump() for r in rects]
        return await _append(
            file_id,
            [
                {
                    "kind": kind,
                    "page": page,
                    "color": color or DEFAULT_COLOR,
                    "opacity": DEFAULT_OPACITY if opacity is None else opacity,
                    "rects": rect_dicts,
                }
            ],
        )

    @mcp.tool(annotations=write("Add Shape Annotation", destructive=False))
    async def add_shape_annotation(
        file_id: FileId,
        kind: Annotated[
            Literal["rectangle", "circle", "line", "arrow"],
            Field(description="Shape from the Viewer's Draw menu."),
        ],
        page: Page,
        x: Annotated[float, Field(description="Start x: left edge (or line start), 0..1 of page width.")],
        y: Annotated[float, Field(description="Start y: top edge (or line start), 0..1 of page height.")],
        w: Annotated[float, Field(description="Width as a page fraction. For line/arrow: end x minus start x (may be negative).")],
        h: Annotated[float, Field(description="Height as a page fraction. For line/arrow: end y minus start y (may be negative).")],
        color: Color = None,
        opacity: Opacity = None,
        stroke_width: Annotated[float, Field(gt=0, le=50, description="Line thickness in CSS pixels.")] = DRAW_STROKE_DEFAULT,
    ) -> dict[str, Any]:
        """Draw a rectangle, circle (ellipse in the box), line or arrow on a PDF page (Viewer
        floating toolbar > Draw > shape, then drag).

        For line and arrow the shape runs from (x, y) to (x + w, y + h), the arrow head at
        the end. Shapes smaller than 0.005 in both directions are ignored by the app and
        rejected here. Polygon, cloud and connected-lines are disabled in this build.
        """
        require_unit("x", x)
        require_unit("y", y)
        if abs(w) < 0.005 and abs(h) < 0.005:
            raise ToolFailure("The shape is too small: |w| or |h| must be at least 0.005 of the page.")
        if not (0 <= x + w <= 1 and 0 <= y + h <= 1):
            raise ToolFailure("The shape must stay on the page: x + w and y + h must be within 0..1.")
        return await _append(
            file_id,
            [
                {
                    "kind": kind,
                    "page": page,
                    "color": color or DEFAULT_COLOR,
                    "opacity": DEFAULT_OPACITY if opacity is None else opacity,
                    "rects": [{"x": x, "y": y, "w": w, "h": h}],
                    "strokeWidth": stroke_width,
                }
            ],
        )

    @mcp.tool(annotations=write("Add Freehand Drawing", destructive=False))
    async def add_freehand_annotation(
        file_id: FileId,
        page: Page,
        points: Annotated[
            list[Point],
            Field(min_length=2, description="The pencil path: at least two points in page fractions."),
        ],
        color: Color = None,
        opacity: Opacity = None,
        stroke_width: Annotated[float, Field(gt=0, le=50, description="Line thickness in CSS pixels.")] = DRAW_STROKE_DEFAULT,
    ) -> dict[str, Any]:
        """Draw a freehand pencil stroke on a PDF page (Viewer floating toolbar > Draw > Pencil).

        'points' is the path in order, each point a page fraction (0..1) from the top-left;
        at least two points are needed. The stroke is appended to the file's annotations.
        """
        for index, point in enumerate(points):
            require_unit(f"points[{index}].x", point.x)
            require_unit(f"points[{index}].y", point.y)
        return await _append(
            file_id,
            [
                {
                    "kind": "draw",
                    "page": page,
                    "color": color or DEFAULT_COLOR,
                    "opacity": DEFAULT_OPACITY if opacity is None else opacity,
                    "rects": [],
                    "points": [p.model_dump() for p in points],
                    "strokeWidth": stroke_width,
                }
            ],
        )

    @mcp.tool(annotations=write("Add Text Box Annotation", destructive=False))
    async def add_text_box_annotation(
        file_id: FileId,
        page: Page,
        x: Annotated[float, Field(description="Left edge of the box, 0..1 of page width.")],
        y: Annotated[float, Field(description="Top edge of the box, 0..1 of page height.")],
        text: Annotated[str, Field(min_length=1, description="Text to type into the box.")],
        color: Color = None,
        font_size: Annotated[float, Field(ge=8, le=72, description="Font size in CSS pixels (8-72).")] = FORM_FILL_DEFAULT_FONT,
        w: Annotated[float, Field(gt=0, le=1, description="Box width as a page fraction.")] = 0.18,
        h: Annotated[float, Field(gt=0, le=1, description="Box height as a page fraction.")] = 0.026,
    ) -> dict[str, Any]:
        """Place a text box on a PDF page and type into it (Viewer floating toolbar > Text, click
        on the page, type). The text is required: the app discards empty text boxes."""
        require_unit("x", x)
        require_unit("y", y)
        if not text.strip():
            raise ToolFailure("'text' cannot be blank: the app removes empty text boxes.")
        return await _append(
            file_id,
            [
                {
                    "kind": "text-box",
                    "page": page,
                    "color": color or DEFAULT_COLOR,
                    "rects": [{"x": x, "y": y, "w": w, "h": h}],
                    "text": text,
                    "fontSize": font_size,
                    "autoFocus": False,
                }
            ],
        )

    @mcp.tool(annotations=write("Add Form Mark Annotation", destructive=False))
    async def add_form_mark_annotation(
        file_id: FileId,
        mark: Annotated[
            Literal["check", "cross", "dot", "ring", "strike"],
            Field(description="Form-fill glyph from the Viewer's Text tool menu."),
        ],
        page: Page,
        x: Annotated[float, Field(description="Centre x of the mark, 0..1 of page width.")],
        y: Annotated[float, Field(description="Centre y of the mark, 0..1 of page height.")],
        color: Color = None,
    ) -> dict[str, Any]:
        """Drop a form-fill mark (check, cross, dot, ring or strike-out line) on a PDF page
        (Viewer floating toolbar > Text > mark, then click). The mark is centred on (x, y).
        For Fill & Sign elements from the E-Sign panel use place_fill_sign_element."""
        require_unit("x", x)
        require_unit("y", y)
        size = FORM_FILL_DEFAULT_SIZE
        return await _append(
            file_id,
            [
                {
                    "kind": f"fill-{mark}",
                    "page": page,
                    "color": color or DEFAULT_COLOR,
                    "rects": [{"x": x - size / 2, "y": y - size / 2, "w": size, "h": size}],
                    "strokeWidth": 1.6,
                    "autoFocus": False,
                }
            ],
        )

    @mcp.tool(annotations=write("Remove PDF Annotation", destructive=True))
    async def remove_pdf_annotation(
        file_id: FileId,
        annotation_id: Annotated[str, Field(description="Annotation id from get_pdf_annotations.")],
    ) -> dict[str, Any]:
        """Delete one annotation from a PDF (the Viewer's delete / Alt-click on an annotation).

        The other annotations of the file are kept. An unknown annotation id is rejected;
        get_pdf_annotations lists the ids.
        """
        client = backend()
        current = await _load(client, file_id)
        remaining = [a for a in current if a.get("id") != annotation_id]
        if len(remaining) == len(current):
            raise ToolFailure(
                f"No annotation with id '{annotation_id}' on this file. Use get_pdf_annotations to list them."
            )
        saved = await _save(client, file_id, remaining)
        return {
            "file_id": file_id,
            "removed": annotation_id,
            "annotation_count": len(saved.get("annotations", [])),
        }
