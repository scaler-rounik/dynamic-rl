"""Attachment tool: read the content of a file attached to a message."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent

from outlook_mcp import client, extract
from outlook_mcp.tools._common import read_only

_MAX_BYTES = 5_000_000
_IMAGE_BLOCK_LIMIT = 4_000_000


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get Attachment"))
    def get_attachment(
        attachment_id: int,
        include_base64: bool = False,
        max_text_chars: int = 100000,
        text_offset: int = 0,
        max_bytes: int = 1500000,
        byte_offset: int = 0,
    ) -> dict[str, Any]:
        """Read a file attached to a message: its text, and on request its raw bytes.

        Use it to read the evidence in an attachment. attachment_id comes from get_message,
        get_conversation or list_messages(detail="full"). What comes back depends on the file:

        * PDF - the text of every page ('--- Page N of M ---' separators) and filled form fields.
        * Excel workbook (.xlsx) - every sheet, one line per row, cells separated by tabs. A
          formula cell shows its stored result followed by the formula in brackets, or just the
          formula when the workbook holds no computed result.
        * Word document (.docx) - headings, paragraphs, and tables with cells joined by ' | '.
        * Text files (CSV, TXT, JSON, HTML, ...) - the decoded text.
        * Images (PNG, JPEG, ...) - the picture itself as an image block (no text exists).
        * Anything else - the bytes as base64.

        Args:
            attachment_id: the attachment id.
            include_base64: also return the file's bytes as base64 in 'content_base64' (for
                saving or parsing the original file yourself). Files with no readable text
                always include it.
            max_text_chars: return at most this many characters of text (1 - 500,000). When
                more remains, text_truncated=true and next_text_offset tells where to continue.
            text_offset: character position to start the text from (to continue a long text).
            max_bytes: return at most this many bytes as base64 (1 - 5,000,000). When more
                remains, bytes_truncated=true and next_byte_offset tells where to continue.
            byte_offset: byte position to start the base64 from.

        Always returned: filename, mime_type, kind (text, pdf, spreadsheet, document, image,
        binary), size in bytes and sha256 of the whole file.
        """
        if not 1 <= max_text_chars <= 500_000:
            raise ToolError("Argument 'max_text_chars' must be between 1 and 500000.")
        if not 1 <= max_bytes <= _MAX_BYTES:
            raise ToolError(f"Argument 'max_bytes' must be between 1 and {_MAX_BYTES}.")
        if text_offset < 0 or byte_offset < 0:
            raise ToolError("Arguments 'text_offset' and 'byte_offset' must not be negative.")
        try:
            content, mime, filename = client.download(f"/api/attachments/{attachment_id}/download")
        except client.BackendError as exc:
            if exc.status != 404:
                raise
            raise ToolError(
                f"No attachment with id {attachment_id}. Attachment ids are listed by get_message, "
                "get_conversation and list_messages(detail=\"full\")."
            ) from exc
        mime = (mime or "application/octet-stream").split(";")[0].strip().lower()
        filename = filename or f"attachment-{attachment_id}"
        text, kind, details = extract.extract_text(filename, mime, content)
        result: dict[str, Any] = {
            "attachment_id": attachment_id,
            "filename": filename,
            "mime_type": mime,
            "kind": kind,
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        if details:
            result["details"] = details
        if text is not None:
            piece = text[text_offset:text_offset + max_text_chars]
            result["content_text"] = piece
            result["text_total_chars"] = len(text)
            if text_offset:
                result["text_offset"] = text_offset
            if text_offset + len(piece) < len(text):
                result["text_truncated"] = True
                result["next_text_offset"] = text_offset + len(piece)
            if kind == "pdf" and not text_offset and details.get("pages_without_text") == details.get("pages"):
                result["note"] = (
                    "No text could be read from this PDF (it is probably a scan). Call again with "
                    "include_base64=true to get the file itself."
                )
        wants_bytes = include_base64 or (text is None and kind != "image")
        if wants_bytes:
            chunk = content[byte_offset:byte_offset + max_bytes]
            result["content_base64"] = base64.b64encode(chunk).decode("ascii")
            result["bytes_returned"] = len(chunk)
            if byte_offset:
                result["byte_offset"] = byte_offset
            if byte_offset + len(chunk) < len(content):
                result["bytes_truncated"] = True
                result["next_byte_offset"] = byte_offset + len(chunk)
        if kind != "image":
            return result
        if len(content) > _IMAGE_BLOCK_LIMIT:
            result["note"] = (
                f"The image is larger than {_IMAGE_BLOCK_LIMIT} bytes and is not shown inline; call again "
                "with include_base64=true (and byte_offset to continue) to download it."
            )
            return result
        result["image"] = "attached as the image block that follows this text"
        shown = extract.image_format(filename, mime, content)
        return CallToolResult(  # type: ignore[return-value]
            content=[
                TextContent(type="text", text=json.dumps(result, indent=2)),
                ImageContent(type="image", data=base64.b64encode(content).decode("ascii"), mimeType=f"image/{shown}"),
            ],
            structuredContent=result,
        )
