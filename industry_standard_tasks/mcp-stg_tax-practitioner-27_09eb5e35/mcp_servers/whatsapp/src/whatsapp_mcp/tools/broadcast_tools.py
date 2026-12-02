"""Business broadcasts: audiences (recipient lists) and sent campaigns."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import compact, require_ids, require_text, ro, rw

MAX_RECIPIENTS = 256  # the audience picker's cap


def _audience(a: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            k: a.get(k)
            for k in (
                "id", "name", "recipient_count", "recipient_chat_ids", "label_ids",
                "muted_until", "archived", "last_broadcast_at", "created_at",
            )
        }
    )


def _broadcast(b: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            k: b.get(k)
            for k in (
                "id", "name", "audience_name", "broadcast_list_id", "message_text", "button",
                "attachment_kind", "attachment_name", "recipient_count", "recipient_chat_ids",
                "estimated_cost", "sent_at", "starred_at", "metrics_synced", "metrics_synced_at",
                "delivered_count", "reply_to_broadcast_id",
            )
        }
    )


async def _recipient_chat_ids(
    chat_ids: Optional[list[str]], contact_ids: Optional[list[str]]
) -> list[str]:
    """Resolve recipients to chat ids; contacts get their 1:1 chat opened, as the picker does."""
    chats = require_ids(chat_ids, "recipient_chat_ids", allow_empty=True)
    contacts = require_ids(contact_ids, "recipient_contact_ids", allow_empty=True)
    if contacts:
        known = {c["id"] for c in await client.get("/v1/contacts")}
        missing = [cid for cid in contacts if cid not in known]
        if missing:
            raise ToolError(
                f"Unknown contact id(s): {', '.join(missing)}. Use list_contacts for valid ids."
            )
        for cid in contacts:
            chat = await client.post("/v1/chats/start-with-contact", {"contact_id": cid})
            chats.append(chat["id"])
    chats = list(dict.fromkeys(chats))
    if not chats:
        raise ToolError(
            "Give at least one recipient in 'recipient_chat_ids' or 'recipient_contact_ids'."
        )
    if len(chats) > MAX_RECIPIENTS:
        raise ToolError(f"An audience can have at most {MAX_RECIPIENTS} recipients (got {len(chats)}).")
    return chats


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Broadcast Audiences"))
    async def list_broadcast_audiences() -> dict[str, Any]:
        """List the broadcast audiences (named recipient lists), newest first.

        Each has its id (bl_...), name, recipient count, label ids, mute state
        and when it was last broadcast to. Use get_broadcast_audience for the
        recipient chat ids.
        """
        rows = await client.get("/v1/broadcast-lists")
        return {"total": len(rows), "audiences": [_audience(a) for a in rows]}

    @mcp.tool(annotations=ro("Get Broadcast Audience"))
    async def get_broadcast_audience(audience_id: str) -> dict[str, Any]:
        """Get one broadcast audience including the chat ids of its recipients."""
        return _audience(await client.get(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}"))

    @mcp.tool(annotations=rw("Create Broadcast Audience", destructive=False))
    async def create_broadcast_audience(
        name: str,
        recipient_chat_ids: Optional[list[str]] = None,
        recipient_contact_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Create a broadcast audience: a named list of recipients for broadcast campaigns.

        `name` is the audience name (max 100 characters). Recipients are given
        as `recipient_chat_ids` (chat ids from list_chats) and/or
        `recipient_contact_ids` (contact ids from list_contacts — each
        contact's 1:1 chat is opened and used); at least one recipient, at most
        256. Unknown chats or contacts are rejected.
        """
        audience_name = require_text(name, "name", max_length=100)
        chats = await _recipient_chat_ids(recipient_chat_ids, recipient_contact_ids)
        created = await client.post(
            "/v1/broadcast-lists", {"name": audience_name, "recipient_chat_ids": chats}
        )
        return _audience(created)

    @mcp.tool(annotations=rw("Update Broadcast Audience", destructive=True))
    async def update_broadcast_audience(
        audience_id: str,
        name: Optional[str] = None,
        recipient_chat_ids: Optional[list[str]] = None,
        recipient_contact_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Rename a broadcast audience and/or replace its whole recipient list.

        Pass `name` to rename (max 100 characters). Pass `recipient_chat_ids`
        and/or `recipient_contact_ids` to replace the recipients: the list you
        give becomes the complete membership, so include everyone who should
        stay (see get_broadcast_audience). At least one recipient is required
        when replacing.
        """
        body: dict[str, Any] = {}
        if name is not None:
            body["name"] = require_text(name, "name", max_length=100)
        if recipient_chat_ids is not None or recipient_contact_ids is not None:
            body["recipient_chat_ids"] = await _recipient_chat_ids(
                recipient_chat_ids, recipient_contact_ids
            )
        if not body:
            raise ToolError("Pass 'name' and/or the new recipients.")
        return _audience(await client.patch(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}", body))

    @mcp.tool(annotations=rw("Delete Broadcast Audience", destructive=True))
    async def delete_broadcast_audience(audience_id: str) -> dict[str, Any]:
        """Delete a broadcast audience. Broadcasts already sent to it are kept. This cannot be undone."""
        await client.delete(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}")
        return {"deleted": True, "audience_id": audience_id}

    @mcp.tool(annotations=rw("Mute Broadcast Audience", destructive=True))
    async def mute_broadcast_audience(
        audience_id: str, duration: Literal["8h", "1w", "always"]
    ) -> dict[str, Any]:
        """Mute notifications for a broadcast audience's conversation.

        `duration` must be '8h', '1w' or 'always'. Use
        unmute_broadcast_audience to undo.
        """
        return _audience(
            await client.post(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}/mute", {"duration": duration})
        )

    @mcp.tool(annotations=rw("Unmute Broadcast Audience", destructive=True))
    async def unmute_broadcast_audience(audience_id: str) -> dict[str, Any]:
        """Turn notifications back on for a muted broadcast audience."""
        return _audience(await client.post(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}/mute", {}))

    @mcp.tool(annotations=rw("Set Broadcast Audience Labels", destructive=True))
    async def set_broadcast_audience_labels(
        audience_id: str, label_ids: list[str]
    ) -> dict[str, Any]:
        """Replace the full set of labels on a broadcast audience with `label_ids`.

        This replaces, it does not add: include labels the audience should
        keep. An empty list removes all labels. Unknown label ids are rejected;
        use list_labels for valid ids.
        """
        ids = require_ids(label_ids, "label_ids", allow_empty=True)
        return _audience(
            await client.post(f"/v1/broadcast-lists/{seg(audience_id, 'Audience')}/labels", {"label_ids": ids})
        )

    @mcp.tool(annotations=ro("List Broadcasts"))
    async def list_broadcasts() -> dict[str, Any]:
        """List the sent broadcast campaigns, newest first (id, audience, message, recipients, star state)."""
        rows = await client.get("/v1/broadcasts")
        return {"total": len(rows), "broadcasts": [_broadcast(b) for b in rows]}

    @mcp.tool(annotations=ro("Get Broadcast"))
    async def get_broadcast(broadcast_id: str) -> dict[str, Any]:
        """Get one sent broadcast with its recipient chat ids and performance-metrics state."""
        return _broadcast(await client.get(f"/v1/broadcasts/{seg(broadcast_id, 'Broadcast')}"))

    @mcp.tool(annotations=rw("Send Broadcast", destructive=False))
    async def send_broadcast(
        audience_id: str,
        text: str,
        button_type: Optional[Literal["custom_reply", "phone_call", "website"]] = None,
        button_text: Optional[str] = None,
        button_value: Optional[str] = None,
    ) -> dict[str, Any]:
        """Send a broadcast: one text message delivered to every recipient chat of an audience.

        `text` is required (1-8000 characters). Each recipient gets the message
        in their own chat, flagged as a broadcast, and the campaign is recorded
        with its recipient count and estimated cost. Optionally attach a
        call-to-action button: `button_type` 'custom_reply' (label only),
        'phone_call' (`button_value` = phone number) or 'website'
        (`button_value` = URL), with `button_text` as the label (max 25
        characters). An audience with no recipients is rejected.
        """
        body: dict[str, Any] = {
            "audience_id": audience_id,
            "text": require_text(text, "text", max_length=8000),
        }
        if button_type is not None:
            label = require_text(button_text, "button_text", max_length=25)
            value = (button_value or "").strip() or None
            if button_type != "custom_reply" and not value:
                raise ToolError(
                    f"'button_value' is required for a '{button_type}' button "
                    "(the phone number or URL)."
                )
            body["button"] = {
                "type": button_type,
                "text": label,
                "value": None if button_type == "custom_reply" else value,
            }
        elif button_text or button_value:
            raise ToolError("Pass 'button_type' together with 'button_text'.")
        return _broadcast(await client.post("/v1/broadcasts", body))

    @mcp.tool(annotations=rw("Star or Unstar Broadcast", destructive=True))
    async def set_broadcast_starred(broadcast_id: str, starred: bool) -> dict[str, Any]:
        """Star a sent broadcast (`starred=true`) or remove its star (`starred=false`)."""
        path = f"/v1/broadcasts/{seg(broadcast_id, 'Broadcast')}/star"
        result = await (client.post(path) if starred else client.delete(path))
        return _broadcast(result)

    @mcp.tool(annotations=rw("Refresh Broadcast Metrics", destructive=True))
    async def refresh_broadcast_metrics(broadcast_id: str) -> dict[str, Any]:
        """Refresh a sent broadcast's performance metrics (the Refresh button in Broadcast details).

        Marks the metrics as synced and stamps the sync time.
        """
        return _broadcast(await client.post(f"/v1/broadcasts/{seg(broadcast_id, 'Broadcast')}/refresh"))

    @mcp.tool(annotations=rw("Rename Broadcast", destructive=True))
    async def rename_broadcast(broadcast_id: str, name: str) -> dict[str, Any]:
        """Give a sent broadcast a display name. Pass an empty string to go back to the default title."""
        return _broadcast(
            await client.patch(
                f"/v1/broadcasts/{seg(broadcast_id, 'Broadcast')}", {"name": (name or "").strip() or None}
            )
        )

    @mcp.tool(annotations=rw("Delete Broadcast", destructive=True))
    async def delete_broadcast(broadcast_id: str) -> dict[str, Any]:
        """Delete a sent broadcast from the campaign history.

        The messages already delivered to recipients stay in their chats. This
        cannot be undone.
        """
        await client.delete(f"/v1/broadcasts/{seg(broadcast_id, 'Broadcast')}")
        return {"deleted": True, "broadcast_id": broadcast_id}
