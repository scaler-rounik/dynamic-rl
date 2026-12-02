"""Labels (the chat-list filter lists)."""

from __future__ import annotations

from typing import Any, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import require_ids, require_text, ro, rw


def _label(label: dict[str, Any]) -> dict[str, Any]:
    return {k: label.get(k) for k in ("id", "name", "dot_color", "position", "is_predefined")}


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Labels"))
    async def list_labels() -> dict[str, Any]:
        """List all labels in display order, with id, name, dot colour, position and `is_predefined`.

        Predefined labels are built in and cannot be renamed, deleted or
        reordered. To see which chats carry a label use list_chats with
        `label_id`.
        """
        labels = await client.get("/v1/labels")
        return {"total": len(labels), "labels": [_label(x) for x in labels]}

    @mcp.tool(annotations=rw("Create Label", destructive=False))
    async def create_label(name: str, chat_ids: Optional[list[str]] = None) -> dict[str, Any]:
        """Create a new label, optionally attaching it to some chats right away.

        `name` is required (max 100 characters) and must not duplicate an
        existing label name. `chat_ids` are chats to tag with the new label.
        The dot colour is assigned by the app and the label is placed last.
        """
        label_name = require_text(name, "name", max_length=100)
        ids = require_ids(chat_ids, "chat_ids", allow_empty=True)
        if ids:
            known = {c["id"] for c in await client.get("/v1/chats", archived=False)}
            known |= {c["id"] for c in await client.get("/v1/chats", archived=True)}
            missing = [cid for cid in ids if cid not in known]
            if missing:
                raise ToolError(
                    f"Unknown chat id(s): {', '.join(missing)}. Use list_chats for valid ids."
                )
        label = await client.post("/v1/labels", {"name": label_name, "chat_ids": ids})
        return {**_label(label), "chat_ids": ids}

    @mcp.tool(annotations=rw("Rename Label", destructive=True))
    async def rename_label(label_id: str, name: str) -> dict[str, Any]:
        """Rename a label you created. `name` max 100 characters and must be unique.

        Predefined (built-in) labels are read-only and are rejected.
        """
        label = await client.patch(
            f"/v1/labels/{seg(label_id, 'Label')}", {"name": require_text(name, "name", max_length=100)}
        )
        return _label(label)

    @mcp.tool(annotations=rw("Delete Label", destructive=True))
    async def delete_label(label_id: str) -> dict[str, Any]:
        """Delete a label you created and remove it from every chat and broadcast audience that had it.

        This cannot be undone. Predefined (built-in) labels cannot be deleted.
        """
        await client.delete(f"/v1/labels/{seg(label_id, 'Label')}")
        return {"deleted": True, "label_id": label_id}

    @mcp.tool(annotations=rw("Reorder Labels", destructive=True))
    async def reorder_labels(label_ids: list[str]) -> dict[str, Any]:
        """Set the display order of the labels you created.

        `label_ids` is the wanted order, top to bottom; the first gets position
        0, the next 1, and so on. Only user-created labels are reordered:
        predefined labels keep their place, and passing one (or an unknown id)
        is rejected. User-created labels you leave out keep their relative
        order after the listed ones. Returns all labels in the new order.
        """
        ids = require_ids(label_ids, "label_ids")
        labels = {x["id"]: x for x in await client.get("/v1/labels")}
        unknown = [i for i in ids if i not in labels]
        if unknown:
            raise ToolError(
                f"Unknown label id(s): {', '.join(unknown)}. Use list_labels for valid ids."
            )
        predefined = [i for i in ids if labels[i].get("is_predefined")]
        if predefined:
            raise ToolError(
                f"Predefined labels cannot be reordered: {', '.join(predefined)}. "
                "Pass only labels with is_predefined=false."
            )
        result = await client.post("/v1/labels/reorder", {"label_ids": ids})
        return {"total": len(result), "labels": [_label(x) for x in result]}
