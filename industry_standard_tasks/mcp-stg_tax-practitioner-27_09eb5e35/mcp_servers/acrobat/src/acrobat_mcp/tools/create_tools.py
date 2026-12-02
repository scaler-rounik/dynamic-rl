"""Create a PDF: blank page, from a web page URL, from clipboard content.

In the UI these PDFs are built in the browser (pdf-lib) and uploaded through
``POST /api/files/upload``; the backend only stores bytes. The tools build the
same documents server-side (``acrobat_mcp.pdfgen``) and upload them the same way.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Annotated, Any
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp import pdfgen
from acrobat_mcp.client import backend
from acrobat_mcp.tools._common import ToolFailure, write
from acrobat_mcp.tools.file_tools import upload_bytes

LEVEL_MIN = 1
LEVEL_MAX = 10000

FolderId = Annotated[
    str | None, Field(description="Folder to create the PDF in (from list_folders). Omit for the root.")
]


def _custom_name(name: str | None) -> str | None:
    """A caller-chosen file name, forced to end in .pdf; None when not given."""
    if name is None or not name.strip():
        return None
    clean = name.strip().replace("\\", "/").split("/")[-1]
    return clean if clean.lower().endswith(".pdf") else f"{clean}.pdf"


async def _create(
    default_name: str, pdf_bytes: bytes, name: str | None, folder_id: str | None
) -> dict[str, Any]:
    """Upload under the app's default name, then rename if another name was asked for.

    The UI offers no name field when creating these PDFs; a different name is a
    create followed by a rename, so that is exactly what is stored.
    """
    created = await upload_bytes(default_name, pdf_bytes, "application/pdf", folder_id=folder_id)
    wanted = _custom_name(name)
    if wanted and wanted != created.get("name"):
        created = await backend().request(
            "PATCH", f"/api/files/{created['id']}", json={"name": wanted}
        )
    return created


def webpage_name_from_url(url: str) -> str:
    """File name the UI derives from a URL (``webpageNameFromUrl`` in WebPagePanel.tsx)."""
    trimmed = url.strip()
    if not trimmed:
        return "Web page.pdf"
    candidate = trimmed if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", trimmed) else f"https://{trimmed}"
    try:
        parts = urlsplit(candidate)
    except ValueError:
        return f"{trimmed}.pdf"
    if not parts.hostname and not parts.path:
        return f"{trimmed}.pdf"
    segments = [segment for segment in parts.path.split("/") if segment]
    base = segments[-1] if segments else (parts.hostname or trimmed)
    stripped = re.sub(r"\.[a-z0-9]{1,5}$", "", base, flags=re.IGNORECASE)
    return f"{stripped}.pdf"


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=write("Create Blank PDF", destructive=False))
    async def create_blank_pdf(
        name: Annotated[
            str | None,
            Field(max_length=512, description="File name ('.pdf' is added if missing). Default 'Untitled.pdf', the app's name; another name is applied as a rename right after creation."),
        ] = None,
        folder_id: FolderId = None,
    ) -> dict[str, Any]:
        """Create a new PDF with a single blank page (Create > Blank page > Create).

        The file is stored in Your Documents as application/pdf and appears in Recent
        ("Only you"). Returns its metadata including the new file id.
        """
        return await _create("Untitled.pdf", pdfgen.blank_pdf(), name, folder_id)

    @mcp.tool(annotations=write("Create PDF from Web Page", destructive=False))
    async def create_pdf_from_web_page(
        url: Annotated[str, Field(min_length=1, description="The web page URL, e.g. 'https://example.com/pricing'.")],
        capture_multiple_levels: Annotated[
            bool, Field(description="The 'Capture multiple levels' checkbox.")
        ] = False,
        levels: Annotated[
            int, Field(description="Number of levels to capture, 1-10000 (used with capture_multiple_levels).")
        ] = 1,
        capture_entire_site: Annotated[
            bool, Field(description="The 'Get entire site' option instead of a level count.")
        ] = False,
        stay_on_same_path: Annotated[bool, Field(description="The 'Stay on same path' checkbox.")] = False,
        stay_on_same_server: Annotated[bool, Field(description="The 'Stay on same server' checkbox.")] = False,
        name: Annotated[
            str | None,
            Field(max_length=512, description="File name. Default: derived from the URL like the app does (last path segment, else the host) + '.pdf'."),
        ] = None,
        folder_id: FolderId = None,
    ) -> dict[str, Any]:
        """Create a PDF from a web page URL (Create > Web page > enter URL > Create).

        The URL is required (blank is rejected). 'levels' must be between 1 and 10000, as
        the app enforces. As in the app, the page is not actually downloaded: the PDF is a
        one-page document carrying the URL, and the capture options are accepted but do not
        change the stored file. Returns the new file's metadata including its id.
        """
        trimmed = url.strip()
        if not trimmed:
            raise ToolFailure("'url' is required and cannot be blank.")
        if not LEVEL_MIN <= levels <= LEVEL_MAX:
            raise ToolFailure(f"'levels': The value must be between {LEVEL_MIN} and {LEVEL_MAX}.")
        created = await _create(
            webpage_name_from_url(trimmed), pdfgen.web_page_pdf(trimmed), name, folder_id
        )
        return {
            **created,
            "source_url": trimmed,
            "capture_options": {
                "capture_multiple_levels": capture_multiple_levels,
                "levels": levels,
                "capture_entire_site": capture_entire_site,
                "stay_on_same_path": stay_on_same_path,
                "stay_on_same_server": stay_on_same_server,
            },
        }

    @mcp.tool(annotations=write("Create PDF from Clipboard", destructive=False))
    async def create_pdf_from_clipboard(
        text: Annotated[
            str | None, Field(description="The clipboard's text content.")
        ] = None,
        image_base64: Annotated[
            str | None,
            Field(description="The clipboard's image (PNG or JPEG) as base64 or a data URL. Takes precedence over text, like the app."),
        ] = None,
        name: Annotated[
            str | None,
            Field(max_length=512, description="File name. Default: 'Clipboard image.pdf' for an image, 'Clipboard contents.pdf' for text."),
        ] = None,
        folder_id: FolderId = None,
    ) -> dict[str, Any]:
        """Create a PDF from clipboard content (Create > Clipboard > Create).

        An MCP server cannot read your clipboard, so pass what it holds: 'image_base64'
        for a copied image (placed on an A4 page) or 'text' for copied text (rendered as
        PDF text). At least one is required; empty content is rejected with the app's
        "Your clipboard is empty." If both are given the image is used.
        """
        if image_base64 is not None and image_base64.strip():
            raw = image_base64.strip()
            if raw.startswith("data:"):
                raw = raw.split(",", 1)[-1]
            try:
                image = base64.b64decode(raw, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ToolFailure(f"'image_base64' is not valid base64: {exc}") from exc
            try:
                pdf_bytes = pdfgen.image_pdf(image)
            except ValueError as exc:
                raise ToolFailure(f"'image_base64' could not be used: {exc}.") from exc
            default_name = "Clipboard image.pdf"
        elif text is not None and text.strip():
            pdf_bytes = pdfgen.text_pdf(text)
            default_name = "Clipboard contents.pdf"
        else:
            raise ToolFailure("Your clipboard is empty. Provide 'text' or 'image_base64'.")
        return await _create(default_name, pdf_bytes, name, folder_id)
