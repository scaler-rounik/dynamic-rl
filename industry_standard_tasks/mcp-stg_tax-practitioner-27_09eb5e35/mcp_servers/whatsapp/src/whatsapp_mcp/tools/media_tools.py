"""Attachments of chat messages: find them, read what they say, download their bytes."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any, Literal, Optional
from urllib.parse import unquote_to_bytes

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent

from whatsapp_mcp import attachments, client
from whatsapp_mcp.client import BackendError
from whatsapp_mcp.tools._helpers import (
    chat_messages,
    chat_not_found,
    compact as drop_empty,
    locate_message,
    media_view,
    page_bounds,
    page_info,
    pick,
    ro,
)

DEFAULT_CHUNK = 256 * 1024
MAX_CHUNK = 2 * 1024 * 1024
DEFAULT_TEXT_CHARS = 100_000
MAX_TEXT_CHARS = 2_000_000
# Pictures a client can display as image content.
_SHOWABLE = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MIN_IMAGE_SIDE = 64
MAX_IMAGE_SIDE = 4096


def _picture(
    data: bytes, content_type: Optional[str], max_side: Optional[int], what: str
) -> tuple[Optional[ImageContent], str, Optional[dict[str, Any]]]:
    """(image content, what the result says about it, the copy's description if a copy was made).

    Without ``max_side`` the file itself is attached. With it, a smaller JPEG
    copy is attached when one can be made (see ``attachments.smaller_copy``).
    """
    note = ""
    if max_side is not None:
        try:
            copy = attachments.smaller_copy(data, max_side)
        except attachments.NoImageLibrary:
            copy = None
            note = " (image_max_side was ignored: this server cannot scale pictures)"
        else:
            if copy is None:
                note = (
                    f" (the file itself: it already fits image_max_side={max_side} and a JPEG copy "
                    "would not be smaller)"
                )
        if copy is not None:
            smaller, width, height = copy
            block = ImageContent(
                type="image", data=base64.b64encode(smaller).decode("ascii"), mimeType="image/jpeg"
            )
            described = {
                "mime_type": "image/jpeg", "width": width, "height": height, "size": len(smaller),
            }
            return block, (
                f"{what} attached as image content: a JPEG copy of {width}x{height} pixels, "
                f"{len(smaller)} bytes instead of {len(data)}"
            ), described
    if content_type in _SHOWABLE:
        block = ImageContent(
            type="image", data=base64.b64encode(data).decode("ascii"), mimeType=content_type,
        )
        return block, f"{what} attached as image content{note}", None
    return None, (
        f"not attached: {content_type} cannot be shown as image content; "
        "get_message_attachment returns the bytes" + note
    ), None


async def _stored_bytes(url: str) -> tuple[bytes, Optional[str]]:
    """The bytes behind a media URL: a file the app stores, or an inline data URL."""
    if url.startswith("data:"):
        header, _, payload = url.partition(",")
        declared = header[5:].split(";")[0].strip() or None
        try:
            if ";base64" in header:
                return base64.b64decode(payload, validate=False), declared
            return unquote_to_bytes(payload), declared
        except (binascii.Error, ValueError) as exc:
            raise ToolError(f"The attachment's inline data could not be decoded ({exc}).") from exc
    return await client.download(url)


async def _attachment(
    message_id: str, chat_id: Optional[str]
) -> tuple[dict[str, Any], dict[str, Any], bytes, Optional[str]]:
    """(message, its media record, the file's bytes, served content type)."""
    message, _ = await locate_message(message_id, chat_id)
    media = message.get("media")
    if not media or not media.get("url"):
        raise ToolError(
            f"Message '{message_id}' has no attachment (it is a '{message.get('type')}' message). "
            "list_message_attachments lists the messages that have one."
        )
    data, served_type = await _stored_bytes(media["url"])
    return message, media, data, served_type


def _describe(
    message: dict[str, Any], media: dict[str, Any], data: bytes, kind: str, content_type: str
) -> dict[str, Any]:
    return drop_empty(
        {
            "message_id": message["id"],
            "chat_id": message.get("chat_id"),
            "from_me": message.get("from_me"),
            "sender_jid": message.get("sender_jid"),
            "sender_display_name": message.get("sender_display_name"),
            "timestamp": message.get("timestamp"),
            "media_type": media.get("media_type"),
            "file_name": media.get("file_name"),
            "caption": media.get("caption"),
            "mime_type": media.get("mimetype"),
            "kind": kind,
            "detected_content_type": content_type,
            "total_size": len(data),
            "sha256": attachments.sha256(data),
        }
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Message Attachments"))
    async def list_message_attachments(
        chat_id: Optional[str] = None,
        media_type: Optional[Literal["image", "video", "document", "audio"]] = None,
        limit: int = 200,
        offset: int = 0,
        compact: bool = False,
    ) -> dict[str, Any]:
        """List the messages that carry an attachment: photos, videos, documents (PDF, spreadsheet, ...) and voice notes.

        With `chat_id`, the attachments of that chat; without it, of every 1:1
        and group chat (main list and Archived). Newest first. `media_type`
        keeps one kind. `total` is how many match; at most `limit` are
        returned (1–1000, default 200), starting at `offset`; `has_more` says
        whether the list was cut and `next_offset` is the `offset` of the next
        page. Each entry gives the message id, chat, sender, time, and the
        attachment's type, MIME type, file name, size, page count, caption,
        pixel size and stored URL — about 0.5 KB an entry. `compact=true`
        keeps the message id, chat, sender name, time and the attachment's
        type, file name, caption, size and page count (about 60% of the
        size); list_messages or get_message returns the rest. Use
        read_message_attachment(message_id) to read what a file says and
        get_message_attachment(message_id) for its bytes.
        """
        if chat_id:
            try:
                chats = [{"id": chat_id, "messages": await chat_messages(chat_id)}]
            except BackendError as exc:
                if exc.status != 404:
                    raise
                raise chat_not_found(chat_id) from exc
            titles: dict[str, Any] = {}
        else:
            listed = [
                *await client.get("/v1/chats", archived=False),
                *await client.get("/v1/chats", archived=True),
            ]
            titles = {c["id"]: c for c in listed}
            chats = [{"id": c["id"], "messages": await chat_messages(c["id"])} for c in listed]
        found: list[dict[str, Any]] = []
        for chat in chats:
            for m in chat["messages"]:
                media = m.get("media")
                if not media or (media_type and media.get("media_type") != media_type):
                    continue
                entry = {
                    "message_id": m["id"],
                    "chat_id": m.get("chat_id"),
                    "chat_title": (titles.get(chat["id"]) or {}).get("title"),
                    "chat_type": None if compact else (titles.get(chat["id"]) or {}).get("type"),
                    "from_me": m.get("from_me"),
                    "sender_jid": (
                        None if compact and (m.get("from_me") or m.get("sender_display_name"))
                        else m.get("sender_jid")
                    ),
                    "sender_display_name": m.get("sender_display_name"),
                    "timestamp": m.get("timestamp"),
                    "deleted_for_everyone": True if m.get("deleted_for_everyone") else None,
                    **(
                        pick(media, "media_type", "file_name", "caption", "file_length", "page_count")
                        if compact else media_view(media)
                    ),
                }
                found.append(drop_empty(entry))
        found.sort(key=lambda e: str(e.get("timestamp") or ""), reverse=True)
        limit, offset = page_bounds(limit, offset, max_limit=1000)
        window = found[offset:offset + limit]
        result: dict[str, Any] = page_info(len(found), offset, len(window))
        if compact:
            result["compact"] = True
        result["attachments"] = window
        return result

    @mcp.tool(annotations=ro("Read Message Attachment"))
    async def read_message_attachment(
        message_id: str,
        chat_id: Optional[str] = None,
        include_image: bool = True,
        max_chars: int = DEFAULT_TEXT_CHARS,
        image_max_side: Optional[int] = None,
    ) -> CallToolResult:
        """Read what the file attached to a message says: the content of a photo, PDF, spreadsheet or text file.

        Use it whenever a message has `media` and you need what is in the file,
        not just its name. The result depends on the file:
        - picture (photo of a notice, receipt, screenshot): the picture itself
          is returned as image content, with its width and height;
        - PDF: `pages` with the text of each page, `page_count`, and the
          first-page preview picture the app shows (when it has one);
        - spreadsheet (.xlsx): `sheets`, each with `rows` (rows[0] is row 1;
          every row is the list of its cell values, formulas given by their
          computed value) and `formulas` (cell -> formula) when it has any;
        - Word document (.docx) or text file (csv, txt, json, ...): `text`;
        - voice note, video or any other file: no text (`readable` false) —
          get_message_attachment returns the bytes.
        Every result also names the file (`file_name`, `caption`, `mime_type`,
        `total_size`, `sha256`) and who sent it. `chat_id` is optional and only
        speeds up the lookup.

        A picture is returned as the file itself, which for a photo is often
        close to 1 MB. `image_max_side` (64–4096, e.g. 1024) returns a smaller
        JPEG copy instead: scaled down so its longer side is at most that many
        pixels, typically a tenth of the bytes and still readable (a picture
        that already fits and would not get smaller is returned as it is);
        `image_copy` then gives the copy's size, `width` / `height` /
        `total_size` stay those of the file, and get_message_attachment
        returns the file unchanged. It applies to a PDF's preview picture too.
        `include_image=false` leaves the picture out (metadata only).
        `max_chars` caps the returned text (default 100000, up to 2000000);
        `truncated` says if it was cut.
        """
        if not 1000 <= int(max_chars) <= MAX_TEXT_CHARS:
            raise ToolError(f"'max_chars' must be between 1000 and {MAX_TEXT_CHARS}.")
        if image_max_side is not None and not MIN_IMAGE_SIDE <= int(image_max_side) <= MAX_IMAGE_SIDE:
            raise ToolError(
                f"'image_max_side' must be between {MIN_IMAGE_SIDE} and {MAX_IMAGE_SIDE} pixels "
                "(leave it out for the picture as it is stored)."
            )
        max_side = None if image_max_side is None else int(image_max_side)
        message, media, data, served_type = await _attachment(message_id, chat_id)
        kind, content_type = attachments.sniff(
            data, media.get("mimetype") or served_type, media.get("file_name") or media.get("url")
        )
        info = _describe(message, media, data, kind, content_type)
        info.update(attachments.read(data, kind, int(max_chars)))
        blocks: list[ImageContent] = []
        if kind == "image":
            width, height = attachments.image_size(data)
            info.update(drop_empty({"width": width, "height": height}))
            if include_image:
                block, said, copy = _picture(data, content_type, max_side, "picture")
                info["image"] = said[len("picture "):] if block is not None else said
                if block is not None:
                    blocks.append(block)
                if copy:
                    info["image_copy"] = copy
        elif kind == "pdf" and include_image:
            preview_url = media.get("preview_url")
            if preview_url:
                try:
                    preview, preview_type = await client.download(preview_url)
                except ToolError:
                    preview, preview_type = b"", None
                if preview:
                    _, sniffed = attachments.sniff(preview, preview_type, preview_url)
                    block, said, copy = _picture(
                        preview, sniffed if sniffed in _SHOWABLE else "image/png", max_side,
                        "first page",
                    )
                    if block is not None:
                        blocks.append(block)
                        info["preview_image"] = said
                        if copy:
                            info["image_copy"] = copy
        return CallToolResult(
            content=[
                TextContent(
                    type="text", text=json.dumps(info, ensure_ascii=False, separators=(",", ":"))
                ),
                *blocks,
            ],
            structuredContent=info,
        )

    @mcp.tool(annotations=ro("Get Message Attachment"))
    async def get_message_attachment(
        message_id: str,
        chat_id: Optional[str] = None,
        offset: int = 0,
        max_bytes: int = DEFAULT_CHUNK,
    ) -> dict[str, Any]:
        """Download the file attached to a message (what the app's Download gives you), base64-encoded.

        Use it when you need the file itself — to parse it with your own tools,
        save it, or check a hash; read_message_attachment is simpler when you
        only need what the file says. `content_base64` holds bytes
        offset..offset+returned_bytes of the file; `total_size` and `sha256`
        describe the whole file. A call returns at most `max_bytes` (default
        262144, up to 2097152): while `eof` is false call again with
        offset=next_offset and concatenate the decoded pieces. `chat_id` is
        optional and only speeds up the lookup.
        """
        if int(offset) < 0:
            raise ToolError("'offset' must be 0 or greater.")
        if not 1 <= int(max_bytes) <= MAX_CHUNK:
            raise ToolError(f"'max_bytes' must be between 1 and {MAX_CHUNK}.")
        message, media, data, served_type = await _attachment(message_id, chat_id)
        total = len(data)
        if int(offset) > total:
            raise ToolError(f"'offset' is {offset} but the file is only {total} bytes long.")
        kind, content_type = attachments.sniff(
            data, media.get("mimetype") or served_type, media.get("file_name") or media.get("url")
        )
        chunk = data[int(offset): int(offset) + int(max_bytes)]
        end = int(offset) + len(chunk)
        info = _describe(message, media, data, kind, content_type)
        info.update(
            {
                "offset": int(offset),
                "returned_bytes": len(chunk),
                "eof": end >= total,
                "next_offset": None if end >= total else end,
                "content_base64": base64.b64encode(chunk).decode("ascii"),
            }
        )
        return info
