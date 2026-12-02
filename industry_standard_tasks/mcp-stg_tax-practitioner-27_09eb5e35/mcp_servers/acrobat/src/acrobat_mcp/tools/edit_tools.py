"""PDF content: read text / text blocks, edit a block's text and formatting.

Reading (``get_pdf_text``) works on the bytes the Viewer draws
(``GET /api/files/{id}/content``): the text comes out as the page shows it, row by
row, and a page that is only a picture is reported as such.

The Viewer's Edit mode stores edits as ``{block_id: BlockEdit}`` and saves the
whole map with ``PUT /api/files/{id}/edits`` (debounced 200 ms). A block's first
edit starts from defaults derived from the layout analysis; the same derivation
is done here (see ``acrobat_mcp.layout``) so the stored record matches the UI's.
Saved edits are overlays: they are applied to the text ``get_pdf_text`` returns.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp import fonts, pdfread
from acrobat_mcp import layout as layout_lib
from acrobat_mcp.client import BackendClient, BackendError, backend
from acrobat_mcp.tools._common import ToolFailure, dense, path_id, read_only, require_pdf, write

# The feature list documents these in addition to the dropdown values in the code
# at this commit; both sets are accepted (the backend stores any font / size).
_DOCUMENTED_FONTS = [
    "Adobe Clean", "Arial", "Calibri", "Cambria", "Courier New", "Georgia", "Gill Sans",
    "Helvetica", "Impact", "Lucida Console", "Palatino Linotype", "Segoe UI", "Tahoma",
    "Times New Roman", "Trebuchet MS", "Verdana", "SF Pro", "Inter", "Roboto",
]
_DOCUMENTED_SIZES = [6, 8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72]

ALLOWED_FONTS = list(dict.fromkeys([*fonts.FONT_OPTIONS, *_DOCUMENTED_FONTS]))
ALLOWED_SIZES = sorted(set(fonts.SIZE_OPTIONS) | set(_DOCUMENTED_SIZES))

FileId = Annotated[str, Field(description="Id of a PDF file from list_files.")]


def _pick(name: str, value: float, options: list[float]) -> float:
    for option in options:
        if abs(float(option) - float(value)) < 1e-9:
            return option
    raise ToolFailure(
        f"'{name}' must be one of {', '.join(str(o) for o in options)} (got {value})."
    )


async def _layout(client: BackendClient, file_id: str, page: int | None = None) -> dict[str, Any]:
    await require_pdf(client, file_id, "Reading or editing PDF content")
    return await client.get(f"/api/files/{path_id(file_id, 'File')}/layout", page=page)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get PDF Text"))
    async def get_pdf_text(
        file_id: Annotated[
            str, Field(description="Id of a PDF from list_files or list_shared_with_me_files (file_id).")
        ],
        page: Annotated[int | None, Field(ge=1, description="Only this 1-based page. Omit for all pages.")] = None,
        layout: Annotated[
            Literal["rows", "blocks"],
            Field(
                description="'rows' (default): one line per visual line of the page, so a table row or a "
                "label and its value stay together, cells separated by a tab. 'blocks': paragraph by "
                "paragraph, blank line between blocks; better for prose set in several columns."
            ),
        ] = "rows",
    ) -> dict[str, Any]:
        """Read what a PDF says, page by page. Use it to read a notice, return, certificate or
        letter, to find text to annotate, or to check an edit.

        The text is taken from the stored document as the Viewer shows it, with saved text edits
        applied. Each page has 'text', 'has_text' and 'image_count'. A page with has_text false
        is a picture (a scan or photo): 'pages_without_text' lists them, and get_file_page_image
        returns such a page as an image. 'overlays' counts what the Viewer draws on top of the
        document and is not part of this text: annotations with their notes (get_pdf_annotations)
        and Fill & Sign elements such as typed-in values (get_fill_sign_placements). Values people
        entered when signing an agreement are on the agreement (list_agreements(file_id=...), then
        get_agreement). Image files have no text: use get_file_page_image for them.
        """
        client = backend()
        meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
        content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
        stored_as, _ = pdfread.sniff(content)
        if stored_as != "pdf":
            if stored_as in pdfread.IMAGE_KINDS:
                raise ToolFailure(
                    f"'{meta.get('name')}' is an image ({stored_as.upper()}), so it has no text to read. "
                    "Use get_file_page_image to look at it, or get_file_content for its bytes."
                )
            raise ToolFailure(
                f"'{meta.get('name')}' is not a PDF ({meta.get('content_type')}), so this tool cannot read it. "
                "get_file_content returns its bytes."
            )
        try:
            doc, _ = pdfread.open_document(content)
        except ValueError as exc:
            raise ToolFailure(f"Could not read '{meta.get('name')}': {exc}.") from exc
        try:
            if page is not None and page > doc.page_count:
                raise ToolFailure(
                    f"'page' is {page} but '{meta.get('name')}' has {doc.page_count} page(s); pages are numbered from 1."
                )
            edits = (await client.get(f"/api/files/{path_id(file_id, 'File')}/edits")).get("edits", {}) or {}
            replacements: dict[int, list[pdfread.Replacement]] = {}
            unplaced_edits = 0
            if edits:
                # Saved edits are keyed by layout block: the block's box says where on the page they go.
                analysis = await client.get(f"/api/files/{path_id(file_id, 'File')}/layout")
                for block_id, edit in edits.items():
                    block = layout_lib.find_block(analysis, block_id)
                    bbox = (block or {}).get("bbox")
                    if not block or not bbox or len(bbox) != 4:
                        unplaced_edits += 1
                        continue
                    replacements.setdefault(int(block.get("page") or 0), []).append(
                        pdfread.Replacement(bbox=tuple(float(v) for v in bbox), text=str(edit.get("content") or ""))
                    )
            pages = []
            for number in range(1, doc.page_count + 1):
                if page is not None and number != page:
                    continue
                target = doc[number - 1]
                text = pdfread.page_text(target, layout, replacements.get(number))
                entry: dict[str, Any] = {
                    "page": number,
                    "text": text,
                    "has_text": bool(text.strip()),
                    "image_count": pdfread.page_image_count(target),
                }
                if replacements.get(number):
                    entry["edited_blocks"] = len(replacements[number])
                pages.append(entry)
            page_count = doc.page_count
        finally:
            doc.close()

        overlays: dict[str, Any] = {"saved_text_edits": len(edits)}
        for key, path, field in (
            ("annotations", f"/api/files/{path_id(file_id, 'File')}/annotations", "annotations"),
            ("fill_sign_placements", f"/api/files/{path_id(file_id, 'File')}/placements", "placements"),
        ):
            try:
                overlays[key] = len((await client.get(path)).get(field, []))
            except BackendError:
                overlays[key] = None
        result: dict[str, Any] = {
            "file_id": file_id,
            "name": meta.get("name"),
            "page_count": page_count,
            "layout": layout,
            "pages": pages,
            "pages_without_text": [p["page"] for p in pages if not p["has_text"]],
            "overlays": overlays,
        }
        if unplaced_edits:
            result["saved_text_edits_not_shown"] = unplaced_edits
        if result["pages_without_text"]:
            result["note"] = (
                "Pages listed in pages_without_text carry no text layer. If image_count is above 0 the page "
                "is a picture: get_file_page_image(file_id, page) returns it."
            )
        return result

    @mcp.tool(annotations=read_only("Get PDF Text Blocks"))
    async def get_pdf_text_blocks(
        file_id: FileId,
        page: Annotated[int | None, Field(ge=1, description="Only this 1-based page. Omit for all pages.")] = None,
        text_contains: Annotated[
            str | None, Field(description="Only blocks whose text contains this (case-insensitive).")
        ] = None,
        compact: Annotated[
            bool,
            Field(
                description="Return only block_id, page, text and bbox_norm for each block, as JSON without "
                "indentation (under half the size). The font, size, style, colour and alignment are in the default form."
            ),
        ] = False,
    ) -> dict[str, Any]:
        """List the editable text blocks of a PDF (what you can click in the Viewer's Edit mode).

        To read what a document says use get_pdf_text; this tool is for where each piece of
        text sits and how it is set. Each block has block_id (the id Edit mode keys the block
        by), page, role, text, font, size, bold, italic, color, align and bbox_norm
        ([x0, y0, x1, y1] page fractions, useful for positioning annotations, text boxes and
        Fill & Sign elements). Blocks that already have a saved edit also carry 'edited': the
        stored override. A form or a return has well over a hundred blocks: 'page' and
        'text_contains' narrow the list, and compact=true keeps every block but drops the
        formatting columns.
        """
        client = backend()
        layout = await _layout(client, file_id, page)
        edits = (await client.get(f"/api/files/{path_id(file_id, 'File')}/edits")).get("edits", {})
        needle = (text_contains or "").strip().lower()
        blocks = []
        for page_layout in layout.get("pages", []):
            for block in page_layout.get("blocks", []):
                summary = layout_lib.summarize_block(block)
                edit = edits.get(block.get("id"))
                if edit:
                    summary["edited"] = edit
                shown = (edit or {}).get("content", summary["text"])
                if needle and needle not in str(shown).lower() and needle not in summary["text"].lower():
                    continue
                if compact:
                    summary = {key: summary[key] for key in ("block_id", "page", "text", "bbox_norm", "edited") if key in summary}
                blocks.append(summary)
        result: dict[str, Any] = {
            "file_id": file_id,
            "page_count": layout.get("pageCount"),
            "block_count": len(blocks),
            "blocks": blocks,
        }
        if compact:
            return dense({**result, "compact": True})  # type: ignore[return-value]  # a CallToolResult carrying this dict
        return result

    @mcp.tool(annotations=write("Edit PDF Text Block", destructive=True))
    async def edit_pdf_text_block(
        file_id: FileId,
        block_id: Annotated[str, Field(description="Block id from get_pdf_text_blocks.")],
        new_text: Annotated[
            str | None,
            Field(description="Replacement text for the whole block. Use '\\n' for line breaks. Omit to keep the text."),
        ] = None,
        font: Annotated[
            str | None,
            Field(description="Font name from the Format Text font list: " + ", ".join(ALLOWED_FONTS) + "."),
        ] = None,
        font_size: Annotated[
            float | None,
            Field(description="Font size in points from the size list: " + ", ".join(str(v) for v in ALLOWED_SIZES) + "."),
        ] = None,
        color: Annotated[
            str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Text colour as hex, e.g. '#d7373f'.")
        ] = None,
        bold: Annotated[bool | None, Field(description="Turn bold on or off.")] = None,
        italic: Annotated[bool | None, Field(description="Turn italic on or off.")] = None,
        underline: Annotated[bool | None, Field(description="Turn underline on or off.")] = None,
        align: Annotated[
            Literal["left", "center", "right", "justify"] | None,
            Field(description="Paragraph alignment (block level only)."),
        ] = None,
        line_spacing: Annotated[
            float | None, Field(description="Line spacing: one of 1, 1.2, 1.4, 1.5, 2, 2.5, 3 (block level only).")
        ] = None,
        paragraph_spacing: Annotated[
            float | None, Field(description="Paragraph spacing after: one of 0, 5, 10, 15, 20, 30, 40, 50, 100.")
        ] = None,
        horizontal_scale: Annotated[
            float | None, Field(description="Horizontal scaling %: one of 80, 85, 90, 95, 100, 105, 110, 115, 120.")
        ] = None,
        character_spacing: Annotated[
            float | None,
            Field(description="Character spacing: one of -1, -0.75, -0.5, -0.25, -0.1, 0, 0.1, 0.25, 0.5, 0.75, 1, 2."),
        ] = None,
        range_start: Annotated[
            int | None,
            Field(ge=0, description="With range_end: apply font/size/color/bold/italic/underline only to this character range of the block text (0-based, inclusive)."),
        ] = None,
        range_end: Annotated[
            int | None, Field(ge=1, description="End of the character range (exclusive).")
        ] = None,
    ) -> dict[str, Any]:
        """Edit a text block of a PDF: change its text and/or its formatting (Viewer > Edit >
        Text, click a block, type, and use the Format Text panel).

        Give at least one change. Formatting applies to the whole block unless range_start
        and range_end select part of the text, in which case font, font_size, color, bold,
        italic and underline apply to that range only (like selecting words first).
        Alignment and spacing options are always block level. Values must come from the
        panel's lists; anything else is rejected. The edit is saved with the file's other
        edits and shows up in get_pdf_text. A file that was shared with you cannot be edited:
        make your own copy with copy_file first.
        """
        style_given = any(v is not None for v in (font, font_size, color, bold, italic, underline))
        block_only_given = any(
            v is not None for v in (align, line_spacing, paragraph_spacing, horizontal_scale, character_spacing)
        )
        if new_text is None and not style_given and not block_only_given:
            raise ToolFailure("Nothing to change: give new_text and/or at least one formatting argument.")
        if (range_start is None) != (range_end is None):
            raise ToolFailure("Give both 'range_start' and 'range_end', or neither.")
        if range_start is not None and not style_given:
            raise ToolFailure(
                "A character range needs at least one of font, font_size, color, bold, italic, underline."
            )

        font_name: str | None = None
        if font is not None:
            font_name = next((f for f in ALLOWED_FONTS if f.lower() == font.strip().lower()), None)
            if font_name is None:
                raise ToolFailure(f"'font' must be one of: {', '.join(ALLOWED_FONTS)} (got {font!r}).")
        if font_size is not None:
            font_size = _pick("font_size", font_size, ALLOWED_SIZES)

        client = backend()
        await require_pdf(client, file_id, "Editing text", own=True)
        layout = await _layout(client, file_id)
        block = layout_lib.find_block(layout, block_id)
        if block is None:
            raise ToolFailure(
                f"No text block with id '{block_id}' in this PDF. Use get_pdf_text_blocks to list block ids."
            )
        stored = await client.get(f"/api/files/{path_id(file_id, 'File')}/edits")
        edits: dict[str, Any] = dict(stored.get("edits", {}))
        image_edits: dict[str, Any] = dict(stored.get("imageEdits", {}))

        previous = edits.get(block_id)
        edit: dict[str, Any] = (
            {k: v for k, v in previous.items() if v is not None}
            if previous
            else layout_lib.default_edit_from_block(block)
        )
        before_text = edit["content"]
        char_styles = layout_lib.block_char_styles(block)
        content_changed = False

        if new_text is not None:
            if new_text == "":
                raise ToolFailure("'new_text' cannot be empty; a block needs some text.")
            edit["content"] = new_text
            content_changed = True

        if range_start is not None and range_end is not None:
            length = layout_lib.u16_length(edit["content"])
            if range_end <= range_start:
                raise ToolFailure("'range_end' must be greater than 'range_start'.")
            if range_end > length:
                raise ToolFailure(
                    f"'range_end' ({range_end}) is beyond the block text, which is {length} characters long."
                )
            run: dict[str, Any] = {"start": range_start, "end": range_end}
            if font_name is not None:
                run["font"] = font_name
                run["fontFamily"] = fonts.build_font_family_chain(font_name)
            if font_size is not None:
                run["size"] = font_size
            if color is not None:
                run["color"] = color
            for key, value in (("bold", bold), ("italic", italic), ("underline", underline)):
                if value is not None:
                    run[key] = value
            edit["runs"] = [*(edit.get("runs") or []), run]
            content_changed = True  # the editor re-serializes the HTML when runs change
        else:
            if font_name is not None:
                edit["font"] = font_name
                edit["fontFamily"] = fonts.build_font_family_chain(font_name)
            if font_size is not None:
                edit["size"] = font_size
            if color is not None:
                edit["color"] = color
            for key, value in (("bold", bold), ("italic", italic), ("underline", underline)):
                if value is not None:
                    edit[key] = value

        if align is not None:
            edit["align"] = align
        if line_spacing is not None:
            edit["lineHeight"] = _pick("line_spacing", line_spacing, fonts.LINE_SPACING_OPTIONS)
        if paragraph_spacing is not None:
            edit["paragraphSpacing"] = _pick("paragraph_spacing", paragraph_spacing, fonts.PARAGRAPH_SPACING_OPTIONS)
        if horizontal_scale is not None:
            edit["horizontalScale"] = _pick("horizontal_scale", horizontal_scale, fonts.HORIZONTAL_SCALE_OPTIONS)
        if character_spacing is not None:
            edit["tracking"] = _pick("character_spacing", character_spacing, fonts.TRACKING_OPTIONS)

        if content_changed:
            edit["contentHtml"] = layout_lib.html_from_rich_runs(
                edit["content"], char_styles, edit.get("runs")
            )

        edits[block_id] = edit
        saved = await client.request(
            "PUT", f"/api/files/{path_id(file_id, 'File')}/edits", json={"edits": edits, "imageEdits": image_edits}
        )
        return {
            "file_id": file_id,
            "block_id": block_id,
            "page": block.get("page"),
            "previous_text": before_text,
            "edit": saved.get("edits", {}).get(block_id, edit),
            "edited_block_count": len(saved.get("edits", {})),
        }

    @mcp.tool(annotations=read_only("Get PDF Edits"))
    async def get_pdf_edits(file_id: FileId) -> dict[str, Any]:
        """Return the saved content edits of a PDF: the per-block text/format overrides made in
        Edit mode ('edits', keyed by block id) and image overrides ('imageEdits')."""
        data = await backend().get(f"/api/files/{path_id(file_id, 'File')}/edits")
        return {
            "file_id": file_id,
            "edited_block_count": len(data.get("edits", {})),
            "edits": data.get("edits", {}),
            "imageEdits": data.get("imageEdits", {}),
        }
