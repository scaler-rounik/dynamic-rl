"""Quick replies: saved '/shortcut' messages."""

from __future__ import annotations

from typing import Any, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import compact, ro, rw


def _qr(q: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {k: q.get(k) for k in ("id", "shortcut", "message_text", "keyword_tags", "created_at")}
    )


def _shortcut(value: str) -> str:
    cleaned = (value or "").strip().lstrip("/").strip()
    if not cleaned:
        raise ToolError("'shortcut' must not be empty (a leading '/' is dropped).")
    if len(cleaned) > 25:
        raise ToolError(f"'shortcut' must be at most 25 characters (got {len(cleaned)}).")
    return cleaned


def _message(value: str) -> str:
    if not (value or "").strip():
        raise ToolError("'message_text' must not be empty.")
    if len(value) > 500:
        raise ToolError(f"'message_text' must be at most 500 characters (got {len(value)}).")
    return value


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Quick Replies"))
    async def list_quick_replies() -> dict[str, Any]:
        """List the saved quick replies (shortcut + message text), newest first."""
        rows = await client.get("/v1/quick-replies")
        return {"total": len(rows), "quick_replies": [_qr(q) for q in rows]}

    @mcp.tool(annotations=rw("Create Quick Reply", destructive=False))
    async def create_quick_reply(shortcut: str, message_text: str) -> dict[str, Any]:
        """Create a quick reply: a shortcut that inserts a saved message when typed as '/shortcut'.

        `shortcut` is at most 25 characters, must be unique, and is stored
        without a leading '/'. `message_text` is the reply, at most 500
        characters. A shortcut that already exists is rejected.
        """
        row = await client.post(
            "/v1/quick-replies",
            {"shortcut": _shortcut(shortcut), "message_text": _message(message_text)},
        )
        return _qr(row)

    @mcp.tool(annotations=rw("Update Quick Reply", destructive=True))
    async def update_quick_reply(
        quick_reply_id: str,
        shortcut: Optional[str] = None,
        message_text: Optional[str] = None,
    ) -> dict[str, Any]:
        """Edit a quick reply's `shortcut` and/or `message_text`. Only the arguments you pass change.

        Same limits as create_quick_reply: shortcut at most 25 characters and
        unique (a leading '/' is dropped), message at most 500 characters.
        """
        body: dict[str, Any] = {}
        if shortcut is not None:
            body["shortcut"] = _shortcut(shortcut)
        if message_text is not None:
            body["message_text"] = _message(message_text)
        if not body:
            raise ToolError("Pass 'shortcut' and/or 'message_text'.")
        return _qr(await client.patch(f"/v1/quick-replies/{seg(quick_reply_id, 'Quick reply')}", body))

    @mcp.tool(annotations=rw("Delete Quick Reply", destructive=True))
    async def delete_quick_reply(quick_reply_id: str) -> dict[str, Any]:
        """Permanently delete a quick reply. This cannot be undone."""
        await client.delete(f"/v1/quick-replies/{seg(quick_reply_id, 'Quick reply')}")
        return {"deleted": True, "quick_reply_id": quick_reply_id}
