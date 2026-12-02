"""Channels: create, follow, edit owned channels, and manage admin invites."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.config import get_settings
from whatsapp_mcp.tools._helpers import (
    chat_view,
    compact,
    contact_view,
    find_chat,
    page_bounds,
    page_info,
    require_ids,
    require_text,
    ro,
    rw,
)

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_U32 = 2**32


def invite_code(chat_id: str) -> str:
    """Port of the frontend's ``inviteCode`` (ChannelsPanel/channelLink.ts).

    The JS runs FNV-1a and an LCG in double-precision floats and truncates
    with ``>>> 0``, so the arithmetic is reproduced in floats to give the very
    same code the browser derives for a channel id.
    """
    h = 2166136261
    units = chat_id.encode("utf-16-le")
    for i in range(0, len(units), 2):
        h = (h ^ int.from_bytes(units[i:i + 2], "little")) % _U32
        h = int(float(h) * 16777619.0) % _U32
    code = ""
    n = h
    for _ in range(18):
        code += _ALPHABET[n % 62]
        n = int(float(n) * 1103515245.0 + 12345.0) % _U32 or 1
    return f"0029Va{code}"


def admin_invite_url(chat_id: str) -> str:
    return f"{get_settings().public_origin}/channel-admin/{invite_code(chat_id)}"


async def _channel(chat_id: str) -> dict[str, Any]:
    chat = await find_chat(chat_id)
    if chat.get("type") != "channel" or not chat.get("channel"):
        raise ToolError(f"Chat '{chat_id}' is not a channel. Use list_channels for channel ids.")
    return chat


async def _owned_channel(chat_id: str, action: str) -> dict[str, Any]:
    chat = await _channel(chat_id)
    if not chat["channel"].get("is_owner"):
        raise ToolError(
            f"Only the channel's owner can {action}. '{chat['channel'].get('name')}' is a channel "
            "you follow, not one you created."
        )
    return chat


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Channels"))
    async def list_channels() -> dict[str, Any]:
        """List the channels the signed-in user follows or owns.

        Each channel has its chat id, name, description, follower_count,
        reactions_mode and the flags `is_owner` (you created it and may edit
        it) and `is_following`. See discover_channels for channels not followed.
        """
        chats = await client.get("/v1/chats", filter="channels")
        return {"total": len(chats), "channels": [chat_view(c) for c in chats]}

    @mcp.tool(annotations=ro("Discover Channels"))
    async def discover_channels(
        query: Optional[str] = None, limit: int = 25, offset: int = 0
    ) -> dict[str, Any]:
        """List public channels the signed-in user does not follow yet (the 'Find channels' directory).

        `query` filters by channel name (case-insensitive) — pass it whenever
        you know the name, the directory can hold hundreds of channels.
        Ordered by follower count, largest first. `total` says how many
        matched; at most `limit` channels are returned (default 25, max 500),
        starting at `offset`; `has_more` says whether the list was cut and
        `next_offset` is the `offset` of the next page. Each channel has its
        chat id (`id`), name (`title`), description and follower_count;
        get_chat gives the full record. Use set_channel_following with a
        channel's chat id to follow it.
        """
        chats = await client.get("/v1/channels/discover")
        if query and query.strip():
            needle = query.strip().lower()
            chats = [c for c in chats if needle in (c.get("title") or "").lower()]
        limit, offset = page_bounds(limit, offset, max_limit=500)
        window = chats[offset:offset + limit]
        return {
            **page_info(len(chats), offset, len(window)),
            "channels": [_directory_view(c) for c in window],
        }

    @mcp.tool(annotations=rw("Create Channel", destructive=False))
    async def create_channel(name: str, description: Optional[str] = None) -> dict[str, Any]:
        """Create a new public channel owned by the signed-in user.

        `name` is required (max 128 characters); `description` is optional
        (max 512). The channel starts with no followers, reactions mode 'all',
        and a 'You created this channel' notice. The owner does not 'follow'
        their own channel.
        """
        body: dict[str, Any] = {
            "name": require_text(name, "name", max_length=128),
            "description": (description or "").strip() or None,
            "profile_picture_url": None,
        }
        if body["description"] and len(body["description"]) > 512:
            raise ToolError("'description' must be at most 512 characters.")
        return chat_view(await client.post("/v1/chats/channels", body))

    @mcp.tool(annotations=rw("Follow or Unfollow Channel", destructive=True))
    async def set_channel_following(chat_id: str, follow: bool) -> dict[str, Any]:
        """Follow a channel (`follow=true`) or unfollow it (`follow=false`).

        The follower count moves by one when the state actually changes. A
        channel you own cannot be followed or unfollowed.
        """
        await _channel(chat_id)
        return chat_view(await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/follow", {"follow": follow}))

    @mcp.tool(annotations=rw("Update Channel", destructive=True))
    async def update_channel(
        chat_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        reactions_mode: Optional[Literal["all", "default", "none"]] = None,
    ) -> dict[str, Any]:
        """Edit a channel you own: its `name`, `description` and/or `reactions_mode`.

        Owner only — a channel you merely follow cannot be edited and is
        rejected. Only the arguments you pass change. `name` max 128
        characters, `description` max 512 (empty string clears it).
        `reactions_mode` says which reactions followers may send: 'all' (any
        emoji), 'default' (the basic set) or 'none'.
        """
        body: dict[str, Any] = {}
        if name is not None:
            body["name"] = require_text(name, "name", max_length=128)
        if description is not None:
            if len(description) > 512:
                raise ToolError("'description' must be at most 512 characters.")
            body["description"] = description
        if reactions_mode is not None:
            body["reactions_mode"] = reactions_mode
        if not body:
            raise ToolError("Pass at least one of 'name', 'description' or 'reactions_mode'.")
        await _owned_channel(chat_id, "edit a channel")
        return chat_view(await client.patch(f"/v1/channels/{seg(chat_id, 'Chat')}", body))

    @mcp.tool(annotations=ro("List Channel Admin Invites"))
    async def list_channel_admin_invites(chat_id: str) -> dict[str, Any]:
        """List the pending admin invites of a channel you own (who was invited, and the invite message id)."""
        await _owned_channel(chat_id, "see a channel's admin invites")
        invites = await client.get(f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites")
        return {"chat_id": chat_id, "total": len(invites), "invites": [_invite_view(i) for i in invites]}

    @mcp.tool(annotations=rw("Invite Channel Admins", destructive=False))
    async def invite_channel_admins(
        chat_id: str, contact_ids: list[str], message: Optional[str] = None
    ) -> dict[str, Any]:
        """Invite one or more contacts to become admins of a channel you own.

        Owner only — invites on a channel you merely follow are rejected.
        `contact_ids` are ids from list_contacts. As in the app, each contact
        first receives the invite as a message in their 1:1 chat (the chat is
        created if needed) and then a pending invite is recorded. `message`
        replaces the default invite text ('Accept this invitation to be an
        admin for my WhatsApp channel, <name>'); the invite link is appended
        automatically. A contact who already has a pending invite is not
        invited twice.
        """
        ids = require_ids(contact_ids, "contact_ids")
        channel = await _owned_channel(chat_id, "invite channel admins")
        by_id = {c["id"]: c for c in await client.get("/v1/contacts")}
        missing = [cid for cid in ids if cid not in by_id]
        if missing:
            raise ToolError(
                f"Unknown contact id(s): {', '.join(missing)}. Use list_contacts for valid ids."
            )
        pending = {
            i["contact"]["id"] for i in await client.get(f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites")
        }
        already = [cid for cid in ids if cid in pending]
        fresh = [cid for cid in ids if cid not in pending]
        channel_name = channel["channel"].get("name") or channel.get("title")
        text = (message or "").strip() or (
            f"Accept this invitation to be an admin for my WhatsApp channel, {channel_name}"
        )
        body_text = f"{text}\n{admin_invite_url(chat_id)}"
        if len(body_text) > 8000:
            raise ToolError("'message' is too long (the message plus invite link must fit 8000 characters).")

        message_ids: dict[str, str] = {}
        for cid in fresh:
            contact_chat = await client.post("/v1/chats/start-with-contact", {"contact_id": cid})
            sent = await client.post(
                f"/v1/chats/{seg(contact_chat['id'], 'Chat')}/messages", {"text": body_text}
            )
            message_ids[cid] = sent["id"]
        invites = await client.get(f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites")
        if fresh:
            invites = await client.post(
                f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites",
                {"contact_ids": fresh, "message_ids": message_ids},
            )
        return {
            "chat_id": chat_id,
            "invited_contact_ids": fresh,
            "already_invited_contact_ids": already,
            "invites": [_invite_view(i) for i in invites],
        }

    @mcp.tool(annotations=rw("Revoke Channel Admin Invite", destructive=True))
    async def revoke_channel_admin_invite(chat_id: str, contact_id: str) -> dict[str, Any]:
        """Revoke a contact's pending admin invite on a channel you own.

        There must be a pending invite for that contact (see
        list_channel_admin_invites); otherwise the call is rejected. The invite
        message already sent to the contact then shows as expired.
        """
        await _owned_channel(chat_id, "revoke channel admin invites")
        pending = await client.get(f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites")
        if contact_id not in {i["contact"]["id"] for i in pending}:
            raise ToolError(
                f"Contact '{contact_id}' has no pending admin invite on this channel; "
                "there is nothing to revoke."
            )
        invites = await client.delete(
            f"/v1/channels/{seg(chat_id, 'Chat')}/admin-invites/{seg(contact_id, 'Contact')}"
        )
        return {
            "chat_id": chat_id,
            "revoked_contact_id": contact_id,
            "invites": [_invite_view(i) for i in invites],
        }


def _directory_view(chat: dict[str, Any]) -> dict[str, Any]:
    """One directory row: what is needed to recognise a channel and follow it."""
    info = chat.get("channel") or {}
    return compact(
        {
            "id": chat.get("id"),
            "title": chat.get("title"),
            "description": info.get("description"),
            "follower_count": info.get("follower_count"),
            "is_verified": info.get("is_verified"),
            "is_following": info.get("is_following"),
        }
    )


def _invite_view(invite: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            "id": invite.get("id"),
            "status": invite.get("status"),
            "contact": contact_view(invite.get("contact")),
            "contact_chat_id": invite.get("contact_chat_id"),
            "message_id": invite.get("message_id"),
        }
    )
