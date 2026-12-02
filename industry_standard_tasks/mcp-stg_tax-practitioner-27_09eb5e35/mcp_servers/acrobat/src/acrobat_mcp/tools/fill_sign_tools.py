"""Fill & Sign: placed elements on a PDF and the saved-signature library.

Placements are one array per file, saved whole with ``PUT /api/files/{id}/placements``
(debounced 600 ms in the UI). Entries follow the frontend's ``Placement`` / ``Stamp``
types (``frontend/components/Viewer/FillSignProvider.tsx``); default sizes follow
``defaultStampSize`` in ``PlacementLayer.tsx``.
"""

from __future__ import annotations

import base64
import uuid
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from acrobat_mcp import layout as layout_lib
from acrobat_mcp import pdfgen, pdfread
from acrobat_mcp.client import BackendClient, BackendError, backend
from acrobat_mcp.tools._common import (
    ToolFailure,
    app_now,
    js_iso,
    new_uuid,
    path_id,
    read_only,
    require_pdf,
    require_unit,
    write,
)

# The Viewer renders pages at 1.4x by default; default stamp sizes are CSS pixels.
VIEWER_ZOOM = 1.4

Element = Literal["text", "check", "cross", "dot", "rectangle", "line", "signature", "initials"]
_GLYPH = {"check": "check", "cross": "x", "dot": "dot", "rectangle": "rect", "line": "dash"}
_GLYPH_TO_ELEMENT = {v: k for k, v in _GLYPH.items()}

# Typed-signature font styles offered by the SignatureDialog (stored key -> label).
FONT_STYLES = {
    "caveat": "Caveat",
    "dancing": "Dancing Script",
    "sacramento": "Sacramento",
    "homemade": "Homemade Apple",
}

FileId = Annotated[str, Field(description="Id of a PDF file from list_files.")]


class StrokePoint(BaseModel):
    """A point of a pen stroke, as fractions (0..1) of the drawing canvas from its top-left."""

    x: float = Field(ge=0, le=1, description="0 = left edge of the canvas, 1 = right edge.")
    y: float = Field(ge=0, le=1, description="0 = top edge of the canvas, 1 = bottom edge.")


async def _load(client: BackendClient, file_id: str) -> list[dict[str, Any]]:
    data = await client.get(f"/api/files/{path_id(file_id, 'File')}/placements")
    return [{k: v for k, v in p.items() if v is not None} for p in data.get("placements", [])]


async def _save(client: BackendClient, file_id: str, placements: list[dict[str, Any]]) -> dict[str, Any]:
    return await client.request(
        "PUT", f"/api/files/{path_id(file_id, 'File')}/placements", json={"placements": placements}
    )


async def _saved_signature(client: BackendClient, signature_id: str) -> dict[str, Any]:
    items = (await client.get("/api/v1/signatures")).get("items", [])
    for item in items:
        if item.get("id") == signature_id:
            return item
    raise ToolFailure(
        f"No saved signature with id '{signature_id}'. Use list_saved_signatures, or "
        "create_saved_signature to add one."
    )


def _describe(placement: dict[str, Any]) -> dict[str, Any]:
    stamp = placement.get("stamp") or {}
    kind = stamp.get("kind")
    if kind == "glyph":
        element = _GLYPH_TO_ELEMENT.get(stamp.get("glyph"), "glyph")
    else:
        element = kind
    return {**placement, "element": element}


def _stamp_for(element: str, text: str | None, signature: dict[str, Any] | None) -> dict[str, Any]:
    if element == "text":
        return {"kind": "text", "value": text or ""}
    if element in _GLYPH:
        return {"kind": "glyph", "glyph": _GLYPH[element]}
    assert signature is not None
    return {"kind": signature["kind"], "sig": signature}


def _default_size_px(stamp: dict[str, Any], page_width_px: float) -> tuple[float, float]:
    """``defaultStampSize`` - sizes in CSS pixels of the rendered page."""
    kind = stamp["kind"]
    if kind == "glyph":
        return 28.0, 28.0
    if kind == "text":
        return min(page_width_px * 0.4, 200.0), 26.0
    sig = stamp["sig"]
    if sig.get("source") == "type":
        text = (sig.get("text") or "").strip() or "Signature"
        return min(page_width_px * 0.65, max(120.0, len(text) * 30.0)), 38.0
    return 220.0, 70.0


def register(mcp: FastMCP) -> None:
    # ------------------------------------------------------------------ #
    # Placements
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=read_only("Get Fill & Sign Placements"))
    async def get_fill_sign_placements(file_id: FileId) -> dict[str, Any]:
        """List the Fill & Sign elements placed on a file: typed text, check / cross / dot /
        rectangle / line marks, and signatures or initials. Each has id, pageIndex (1-based),
        x, y, w, h (page fractions from the top-left), rotation, the stored 'stamp' (a typed
        value is stamp.value), a readable 'element' type and 'on_line': the document's own text
        on the line where the element sits, so you can tell which form line a value was typed
        on (empty when it sits in blank space)."""
        client = backend()
        placements = [_describe(p) for p in await _load(client, file_id)]
        if placements:
            try:
                content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
                doc, kind = pdfread.open_document(content)
            except (BackendError, ValueError):
                doc, kind = None, ""
            if doc is not None:
                try:
                    if kind == "pdf":
                        for placement in placements:
                            number = int(placement.get("pageIndex") or 0)
                            if 1 <= number <= doc.page_count:
                                placement["on_line"] = pdfread.line_at(
                                    doc[number - 1], float(placement.get("y") or 0), float(placement.get("h") or 0)
                                )
                finally:
                    doc.close()
        return {"file_id": file_id, "placement_count": len(placements), "placements": placements}

    @mcp.tool(annotations=write("Place Fill & Sign Element", destructive=False))
    async def place_fill_sign_element(
        file_id: FileId,
        element: Annotated[
            Element,
            Field(
                description="What to place: 'text' (typed text), 'check', 'cross', 'dot', 'rectangle', "
                "'line', or a saved 'signature' / 'initials'."
            ),
        ],
        page: Annotated[int, Field(ge=1, description="1-based page number.")],
        x: Annotated[float, Field(description="Left edge of the element, 0..1 of page width.")],
        y: Annotated[float, Field(description="Top edge of the element, 0..1 of page height.")],
        text: Annotated[
            str | None, Field(description="The text to type. Required for element 'text'.")
        ] = None,
        signature_id: Annotated[
            str | None,
            Field(description="Saved signature id from list_saved_signatures, for 'signature' / 'initials'."),
        ] = None,
        signature_text: Annotated[
            str | None,
            Field(description="Alternative to signature_id: type a one-off signature / initials that is used on this document only and NOT saved to your library."),
        ] = None,
        signature_font_style: Annotated[
            Literal["caveat", "dancing", "sacramento", "homemade"],
            Field(description="Style for signature_text: caveat, dancing (Dancing Script), sacramento, homemade (Homemade Apple)."),
        ] = "caveat",
        w: Annotated[
            float | None, Field(gt=0, le=1, description="Width as a page fraction. Default: the app's size for that element.")
        ] = None,
        h: Annotated[
            float | None, Field(gt=0, le=1, description="Height as a page fraction. Default: the app's size for that element.")
        ] = None,
    ) -> dict[str, Any]:
        """Place a Fill & Sign element on a PDF page (Viewer > E-Sign > Fill & Sign tool, then
        click on the page).

        'text' needs 'text'. 'signature' and 'initials' need either the 'signature_id' of a
        saved signature of that kind (see list_saved_signatures / create_saved_signature) or
        'signature_text' for a one-off typed signature that is not saved (the dialog with
        "Save signature" unchecked). The element's top-left corner goes at (x, y); it is kept
        inside the page. The placement is appended to the file's placements and its id is
        returned. A file that was shared with you cannot be filled in: make your own copy with
        copy_file first.
        """
        require_unit("x", x)
        require_unit("y", y)
        client = backend()
        await require_pdf(client, file_id, "Fill & Sign", own=True)

        signature: dict[str, Any] | None = None
        if element == "text":
            if text is None or not text.strip():
                raise ToolFailure("Element 'text' needs a non-blank 'text' argument.")
        elif element in ("signature", "initials"):
            if bool(signature_id) == bool(signature_text and signature_text.strip()):
                raise ToolFailure(
                    f"Element '{element}' needs exactly one of 'signature_id' (a saved one, see "
                    "list_saved_signatures) or 'signature_text' (a one-off typed one)."
                )
            if signature_id:
                signature = await _saved_signature(client, signature_id)
                if signature.get("kind") != element:
                    raise ToolFailure(
                        f"Saved signature '{signature_id}' is of kind '{signature.get('kind')}', not '{element}'."
                    )
            else:
                assert signature_text is not None
                # Same object the dialog builds when "Save signature" is unchecked.
                signature = {
                    "id": f"draft-{uuid.uuid4().hex[:8]}",
                    "kind": element,
                    "source": "type",
                    "text": signature_text.strip(),
                    "font_family": signature_font_style,
                    "image_data": None,
                    "created_at": js_iso(await app_now(client)),
                }
        if element != "text" and text is not None:
            raise ToolFailure("'text' is only used with element 'text'.")
        if element not in ("signature", "initials") and (signature_id is not None or signature_text is not None):
            raise ToolFailure("'signature_id' / 'signature_text' are only used with element 'signature' or 'initials'.")

        layout = await client.get(f"/api/files/{path_id(file_id, 'File')}/layout", page=page)
        page_layout = layout_lib.get_page(layout, page)
        if page_layout is None:
            raise ToolFailure(f"Page {page} does not exist in this PDF.")
        page_w_px = float(page_layout["width"]) * VIEWER_ZOOM
        page_h_px = float(page_layout["height"]) * VIEWER_ZOOM

        stamp = _stamp_for(element, text, signature)
        default_w_px, default_h_px = _default_size_px(stamp, page_w_px)
        width = w if w is not None else default_w_px / page_w_px
        height = h if h is not None else default_h_px / page_h_px
        placement = {
            "id": new_uuid(),
            "pageIndex": page,
            "x": max(0.0, min(1 - width, x)),
            "y": max(0.0, min(1 - height, y)),
            "w": width,
            "h": height,
            "pageRotation": int(page_layout.get("rotation") or 0),
            "stamp": stamp,
        }
        current = await _load(client, file_id)
        current.append(placement)
        saved = await _save(client, file_id, current)
        return {
            "file_id": file_id,
            "placed": _describe(placement),
            "placement_count": len(saved.get("placements", [])),
        }

    @mcp.tool(annotations=write("Update Fill & Sign Placement", destructive=True))
    async def update_fill_sign_placement(
        file_id: FileId,
        placement_id: Annotated[str, Field(description="Placement id from get_fill_sign_placements.")],
        x: Annotated[float | None, Field(description="New left edge, 0..1 of page width.")] = None,
        y: Annotated[float | None, Field(description="New top edge, 0..1 of page height.")] = None,
        w: Annotated[float | None, Field(gt=0, le=1, description="New width as a page fraction.")] = None,
        h: Annotated[float | None, Field(gt=0, le=1, description="New height as a page fraction.")] = None,
        text: Annotated[str | None, Field(description="New text (text elements only).")] = None,
        switch_to: Annotated[
            Element | None,
            Field(description="Change the element's type, e.g. a signature into a check mark."),
        ] = None,
        signature_id: Annotated[
            str | None, Field(description="Saved signature id, needed when switching to 'signature' / 'initials'.")
        ] = None,
    ) -> dict[str, Any]:
        """Move, resize, retype or switch the type of a placed Fill & Sign element (drag /
        resize handles / "Switch to" in the placement toolbar). Give at least one change."""
        if all(v is None for v in (x, y, w, h, text, switch_to)):
            raise ToolFailure("Nothing to change: give x, y, w, h, text and/or switch_to.")
        for name, value in (("x", x), ("y", y)):
            if value is not None:
                require_unit(name, value)
        client = backend()
        await require_pdf(client, file_id, "Fill & Sign", own=True)
        current = await _load(client, file_id)
        target = next((p for p in current if p.get("id") == placement_id), None)
        if target is None:
            raise ToolFailure(
                f"No placement with id '{placement_id}' on this file. Use get_fill_sign_placements."
            )
        if switch_to is not None:
            signature = None
            if switch_to in ("signature", "initials"):
                if not signature_id:
                    raise ToolFailure(f"Switching to '{switch_to}' needs 'signature_id'.")
                signature = await _saved_signature(client, signature_id)
                if signature.get("kind") != switch_to:
                    raise ToolFailure(
                        f"Saved signature '{signature_id}' is of kind '{signature.get('kind')}', not '{switch_to}'."
                    )
            new_text = text if text is not None else (target.get("stamp") or {}).get("value", "")
            target["stamp"] = _stamp_for(switch_to, new_text, signature)
        elif text is not None:
            if (target.get("stamp") or {}).get("kind") != "text":
                raise ToolFailure("'text' can only be changed on a text element.")
            target["stamp"] = {"kind": "text", "value": text}
        for key, value in (("w", w), ("h", h)):
            if value is not None:
                target[key] = value
        for key, value, size_key in (("x", x, "w"), ("y", y, "h")):
            if value is not None:
                target[key] = max(0.0, min(1 - float(target.get(size_key, 0)), value))
        saved = await _save(client, file_id, current)
        return {
            "file_id": file_id,
            "updated": _describe(target),
            "placement_count": len(saved.get("placements", [])),
        }

    @mcp.tool(annotations=write("Remove Fill & Sign Placement", destructive=True))
    async def remove_fill_sign_placement(
        file_id: FileId,
        placement_id: Annotated[str, Field(description="Placement id from get_fill_sign_placements.")],
    ) -> dict[str, Any]:
        """Delete a placed Fill & Sign element (Delete/Backspace or the toolbar's delete button).

        The file's other placements are kept. An unknown placement id is rejected;
        get_fill_sign_placements lists the ids.
        """
        client = backend()
        await require_pdf(client, file_id, "Fill & Sign", own=True)
        current = await _load(client, file_id)
        remaining = [p for p in current if p.get("id") != placement_id]
        if len(remaining) == len(current):
            raise ToolFailure(
                f"No placement with id '{placement_id}' on this file. Use get_fill_sign_placements."
            )
        saved = await _save(client, file_id, remaining)
        return {
            "file_id": file_id,
            "removed": placement_id,
            "placement_count": len(saved.get("placements", [])),
        }

    # ------------------------------------------------------------------ #
    # Saved signatures
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=read_only("List Saved Signatures"))
    async def list_saved_signatures(
        kind: Annotated[
            Literal["signature", "initials"] | None, Field(description="Only this kind.")
        ] = None,
    ) -> dict[str, Any]:
        """List your saved signatures and initials (the chips in the Signature menu), newest
        first. Each has id, kind ('signature' or 'initials'), source ('type' or 'draw'),
        text and font_family for typed ones, and whether it has image data."""
        items = (await backend().get("/api/v1/signatures")).get("items", [])
        out = []
        for item in items:
            if kind and item.get("kind") != kind:
                continue
            image = item.get("image_data")
            out.append(
                {
                    "id": item.get("id"),
                    "kind": item.get("kind"),
                    "source": item.get("source"),
                    "text": item.get("text"),
                    "font_family": item.get("font_family"),
                    "has_image": bool(image),
                    "image_data_length": len(image) if image else 0,
                    "created_at": item.get("created_at"),
                }
            )
        return {"total": len(out), "signatures": out}

    @mcp.tool(annotations=write("Create Saved Signature", destructive=False))
    async def create_saved_signature(
        kind: Annotated[
            Literal["signature", "initials"], Field(description="Save as a signature or as initials.")
        ],
        text: Annotated[
            str | None, Field(description="The name or initials to type (the dialog's Type tab).")
        ] = None,
        font_style: Annotated[
            Literal["caveat", "dancing", "sacramento", "homemade"],
            Field(description="Typed style: caveat (Caveat), dancing (Dancing Script), sacramento (Sacramento), homemade (Homemade Apple)."),
        ] = "caveat",
        strokes: Annotated[
            list[list[StrokePoint]] | None,
            Field(
                description="A drawn signature (the dialog's Draw tab) as pen strokes: a list of strokes, each a "
                "list of at least two points {x, y} in 0..1 of the drawing canvas (origin top-left, the canvas is "
                "3 times wider than tall). The server renders them to the PNG the app stores. "
                "Example: [[{\"x\":0.1,\"y\":0.6},{\"x\":0.3,\"y\":0.3},{\"x\":0.5,\"y\":0.7}]]."
            ),
        ] = None,
        image_data: Annotated[
            str | None,
            Field(description="Alternative to 'strokes' for a drawn signature: a ready-made PNG data URL ('data:image/png;base64,...')."),
        ] = None,
    ) -> dict[str, Any]:
        """Create a saved signature or initials that stays in your signature library (Signature
        dialog with "Save signature" checked).

        Give exactly one of: 'text' for a typed signature (source 'type', optionally with
        font_style), or 'strokes' / 'image_data' for a drawn one (source 'draw'). The Image tab
        is disabled in the app, so only typed and drawn signatures exist. Returns the saved
        signature including its id, which place_fill_sign_element accepts.
        """
        given = [name for name, value in (("text", text), ("strokes", strokes), ("image_data", image_data)) if value is not None]
        if len(given) != 1:
            raise ToolFailure(
                "Provide exactly one of 'text' (typed), 'strokes' (drawn) or 'image_data' (drawn, as a PNG data URL)."
                + (f" Got: {', '.join(given)}." if given else "")
            )
        if text is not None:
            if not text.strip():
                raise ToolFailure("'text' cannot be blank.")
            body = {
                "kind": kind,
                "source": "type",
                "text": text.strip(),
                "font_family": font_style,
                "image_data": None,
            }
        else:
            if strokes is not None:
                usable = [stroke for stroke in strokes if len(stroke) >= 2]
                if not usable or len(usable) != len(strokes):
                    raise ToolFailure(
                        "'strokes' needs at least one stroke and every stroke needs at least two points."
                    )
                png = pdfgen.strokes_png([[(p.x, p.y) for p in stroke] for stroke in usable])
                image_data = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            assert image_data is not None
            if not image_data.startswith("data:image/"):
                raise ToolFailure("'image_data' must be an image data URL starting with 'data:image/'.")
            body = {
                "kind": kind,
                "source": "draw",
                "text": None,
                "font_family": None,
                "image_data": image_data,
            }
        created = await backend().request("POST", "/api/v1/signatures", json=body)
        image = created.get("image_data")
        return {
            **{k: v for k, v in created.items() if k != "image_data"},
            "has_image": bool(image),
        }

    @mcp.tool(annotations=write("Delete Saved Signature", destructive=True))
    async def delete_saved_signature(
        signature_id: Annotated[str, Field(description="Signature id from list_saved_signatures.")],
    ) -> dict[str, Any]:
        """Permanently delete a saved signature or initials from your library (the x on its chip).
        Elements already placed on documents keep their own copy."""
        await backend().request("DELETE", f"/api/v1/signatures/{path_id(signature_id, 'Signature')}")
        return {"deleted": True, "signature_id": signature_id}
