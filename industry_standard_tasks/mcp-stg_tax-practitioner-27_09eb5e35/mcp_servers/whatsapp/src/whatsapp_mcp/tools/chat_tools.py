"""Chat-list management: find chats and change per-chat state (pin, archive, mute, ...)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import (
    app_time,
    chat_row,
    chat_view,
    find_chat,
    page_bounds,
    page_info,
    require_ids,
    ro,
    rw,
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Chats"))
    async def list_chats(
        archived: bool = False,
        filter: Optional[Literal["all", "unread", "favorites", "groups", "channels"]] = None,
        query: Optional[str] = None,
        label_id: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
        compact: bool = False,
    ) -> dict[str, Any]:
        """List the chats in the sidebar (1:1 chats, groups, followed/owned channels).

        Use this first to discover chat ids. Pinned chats come first, then most
        recent activity. `archived=true` returns the Archived section instead of
        the main list. `filter` is the sidebar chip: 'unread', 'favorites',
        'groups' or 'channels' ('all'/omitted = no chip). `query` keeps chats
        whose title, phone number or JID contains the text (case-insensitive)
        and, like the app's search box, also finds archived chats (each chat
        says `is_archived`). `label_id` keeps chats carrying that label.

        By default each chat comes with everything the app holds on it: its
        flags (is_pinned, is_archived, is_favorite, is_muted, unread_count,
        marked_unread), notes, draft_text, label_ids and the linked contact /
        group / channel summary — about 0.8 KB a chat. `compact=true` returns
        each chat as its row in the chat list instead (about a third of the
        size): id, type, title, the last message's preview, sender prefix and
        time, and only the flags, unread counts, draft and labels that are
        set. It leaves out the notes (`has_notes` marks a chat that has some),
        the contact card and the group details; get_chat(chat_id) or the
        default form returns them.

        `total` is how many chats match. At most `limit` are returned (default
        200, max 1000), starting at `offset`; `has_more` says whether the list
        was cut, and `next_offset` is the `offset` of the next page.
        `current_time` is the app's own clock — the workspace's current date
        and time, which the chat list's times are relative to; it is not the
        terminal's clock. When `query` or `label_id` matches no chat, `hint`
        names the tools that look where the app's search box also looks
        (contacts, message text) or that give the label ids.
        """
        chats = await client.get("/v1/chats", archived=archived, filter=filter)
        if query and query.strip():
            needle = query.strip().lower()
            if not archived:
                # The app's search box finds a chat in the Archived section as well.
                chats = [*chats, *await client.get("/v1/chats", archived=True, filter=filter)]

            def matches(chat: dict[str, Any]) -> bool:
                contact = chat.get("contact") or {}
                haystack = [
                    chat.get("title"), chat.get("jid"), contact.get("phone_e164"),
                    contact.get("saved_name"), contact.get("push_name"),
                ]
                return any(needle in str(h).lower() for h in haystack if h)

            chats = [c for c in chats if matches(c)]
        if label_id:
            chats = [c for c in chats if label_id in (c.get("label_ids") or [])]
        limit, offset = page_bounds(limit, offset, max_limit=1000)
        window = chats[offset:offset + limit]
        result: dict[str, Any] = {}
        now = await app_time()
        if now:
            result["current_time"] = now
        result.update(page_info(len(chats), offset, len(window)))
        if compact:
            result["compact"] = True
        if not chats and query and query.strip():
            result["hint"] = (
                f"No chat's title, phone number or JID contains '{query.strip()}'"
                + (" in the Archived section" if archived else " (main list and Archived)")
                + (f" under the '{filter}' filter" if filter and filter != "all" else "")
                + (" with that label" if label_id else "")
                + ". A person can be a contact without a chat, or only be mentioned in other "
                "chats: list_contacts(query=...) searches contacts and search_messages(query=...) "
                "searches message text."
            )
        elif not chats and label_id:
            result["hint"] = (
                f"No chat in the {'Archived section' if archived else 'main list'} carries the "
                f"label '{label_id}'. list_labels gives the label ids."
            )
        result["chats"] = [chat_row(c) if compact else chat_view(c) for c in window]
        return result

    @mcp.tool(annotations=ro("Get Chat"))
    async def get_chat(chat_id: str) -> dict[str, Any]:
        """Get one chat by id (active, archived, or a discoverable channel).

        Returns the chat's type, title, flags, notes, draft, label_ids and its
        contact / group / channel details. Use list_chats to find the id.
        """
        return chat_view(await find_chat(chat_id))

    @mcp.tool(annotations=rw("Pin or Unpin Chat", destructive=True))
    async def set_chat_pinned(chat_id: str, pinned: bool) -> dict[str, Any]:
        """Pin a chat to the top of the chat list (`pinned=true`) or unpin it (`pinned=false`).

        At most 3 chats can be pinned at once; channels have their own pool of
        at most 2. Pinning past the limit is rejected — unpin another chat
        first. A newly pinned chat goes to the very top. Unpinning clears its
        pin order.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/pin", {"pinned": pinned})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Archive or Unarchive Chat", destructive=True))
    async def set_chat_archived(chat_id: str, archived: bool) -> dict[str, Any]:
        """Move a chat into the Archived section (`archived=true`) or back to the main list (`archived=false`).

        Archived chats are hidden from list_chats unless `archived=true` is passed there.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/archive", {"archived": archived})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Add or Remove Chat Favorite", destructive=True))
    async def set_chat_favorite(chat_id: str, favorite: bool) -> dict[str, Any]:
        """Add a chat to Favourites (`favorite=true`) or remove it (`favorite=false`).

        Favourite chats appear under the 'favorites' filter of list_chats.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/favorite", {"favorite": favorite})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Mute Chat", destructive=True))
    async def mute_chat(chat_id: str, duration: Literal["8h", "1w", "always"]) -> dict[str, Any]:
        """Mute a chat's notifications.

        `duration` must be '8h' (8 hours), '1w' (1 week) or 'always'
        (indefinitely — stored as a far-future date). Use unmute_chat to undo.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/mute", {"duration": duration})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Unmute Chat", destructive=True))
    async def unmute_chat(chat_id: str) -> dict[str, Any]:
        """Turn notifications back on for a muted chat (clears its muted-until time)."""
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/mute", {})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Mark Chat as Read", destructive=True))
    async def mark_chat_read(chat_id: str) -> dict[str, Any]:
        """Mark a chat as read, as opening the conversation does.

        Zeroes the unread and unread-mention counters, clears a manual
        'marked as unread' flag, and marks incoming messages as read.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/read")
        return chat_view(chat)

    @mcp.tool(annotations=rw("Mark Chat as Unread", destructive=True))
    async def mark_chat_unread(chat_id: str) -> dict[str, Any]:
        """Mark a chat as unread: sets the sticky unread dot without changing any message.

        The flag is cleared the next time the chat is marked read.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/unread")
        return chat_view(chat)

    @mcp.tool(annotations=rw("Set Chat Notes", destructive=True))
    async def set_chat_notes(chat_id: str, notes: str) -> dict[str, Any]:
        """Save the private notes attached to a chat (visible only to the business owner).

        Replaces any existing notes. Leading/trailing whitespace is trimmed.
        Pass an empty string to clear the notes.
        """
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/notes", {"notes": notes})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Set Chat Draft", destructive=True))
    async def set_chat_draft(chat_id: str, draft_text: str) -> dict[str, Any]:
        """Save a partially typed message as the chat's draft (shown as 'Draft: ...' in the chat list).

        Replaces any existing draft; whitespace is trimmed. Pass an empty string
        to clear the draft. A draft is not a sent message — use
        send_text_message to send. Sending a message clears the draft.
        """
        chat = await client.patch(f"/v1/chats/{seg(chat_id, 'Chat')}/draft", {"draft_text": draft_text})
        return chat_view(chat)

    @mcp.tool(annotations=rw("Set Disappearing Messages Timer", destructive=True))
    async def set_disappearing_messages_timer(
        chat_id: str, seconds: Literal[0, 86400, 604800, 7776000]
    ) -> dict[str, Any]:
        """Set a chat's disappearing-messages timer, in seconds.

        Allowed values (the options the app offers): 0 = off, 86400 = 24 hours,
        604800 = 7 days, 7776000 = 90 days. Works for 1:1 chats and groups;
        channels have no such setting and are rejected. When the value
        changes, a system notice is added to the conversation ('You turned on
        disappearing messages. ...', 'You updated the message timer. ...' or
        'You turned off disappearing messages.') and the chat moves to the top
        of the list. To set one timer on many chats at once, use
        apply_disappearing_timer_to_chats.
        """
        target = await find_chat(chat_id)
        if target.get("type") == "channel":
            raise ToolError(
                f"'{target.get('title') or chat_id}' is a channel; disappearing messages can only be "
                "set on 1:1 chats and groups."
            )
        chat = await client.post(
            f"/v1/chats/{seg(chat_id, 'Chat')}/ephemeral", {"ephemeral_duration": seconds}
        )
        return chat_view(chat)

    @mcp.tool(annotations=rw("Apply Disappearing Timer to Chats", destructive=True))
    async def apply_disappearing_timer_to_chats(
        chat_ids: list[str], seconds: Literal[86400, 604800, 7776000]
    ) -> dict[str, Any]:
        """Turn on disappearing messages in several existing chats at once.

        This is Settings > Privacy > Default message timer > 'apply ... to
        existing chats by selecting them': pick the chats (`chat_ids`, from
        list_chats) and one timer for all of them — 86400 = 24 hours, 604800 =
        7 days, 7776000 = 90 days. (The default for new chats is a separate
        setting: update_privacy_settings(default_message_timer=...); to turn a
        chat's timer off use set_disappearing_messages_timer(seconds=0).)

        Only 1:1 chats and groups can be picked — not channels, broadcast
        lists or community announcement groups — and not a group where only
        admins may edit the group settings and you are not one, nor a chat
        with a verified business account; such ids are rejected and nothing
        changes. Each chat whose timer changes gets a notice in its
        conversation and moves to the top of the chat list. Returns
        `updated_chat_ids` and `unchanged_chat_ids` (already on that timer).
        """
        ids = require_ids(chat_ids, "chat_ids")
        if len(ids) > 2000:
            raise ToolError("'chat_ids' accepts at most 2000 chats per call.")
        picker = {row["id"]: row for row in await client.get("/v1/disappearing/candidates")}
        not_offered = [cid for cid in ids if cid not in picker]
        if not_offered:
            raise ToolError(
                f"Not a chat the timer can be applied to: {', '.join(not_offered)}. Only 1:1 chats "
                "and groups you are in are offered (not channels, broadcast lists or community "
                "announcement groups); chat ids come from list_chats. Nothing was changed."
            )
        locked = [cid for cid in ids if not picker[cid].get("can_edit", True)]
        if locked:
            names = ", ".join(f"'{picker[cid].get('title')}' ({cid})" for cid in locked)
            raise ToolError(
                f"The app does not let you set the timer of {names}: only admins can edit that "
                "group's settings, or the chat is with a verified business account. Nothing was "
                "changed."
            )
        result = await client.post(
            "/v1/disappearing/apply", {"chat_ids": ids, "ephemeral_duration": seconds}
        )
        updated = list(result.get("updated_chat_ids") or [])
        return {
            "seconds": seconds,
            "updated_chat_ids": updated,
            "unchanged_chat_ids": [cid for cid in ids if cid not in updated],
        }

    @mcp.tool(annotations=rw("Clear Chat Messages", destructive=True))
    async def clear_chat_messages(chat_id: str, keep_starred: bool = False) -> dict[str, Any]:
        """Permanently delete every message in a chat while keeping the chat itself.

        This cannot be undone. With `keep_starred=true` starred messages are
        kept. The chat's preview and unread counters are reset.
        """
        chat = await client.post(
            f"/v1/chats/{seg(chat_id, 'Chat')}/clear", {"keep_starred": keep_starred}
        )
        return chat_view(chat)

    @mcp.tool(annotations=rw("Delete Chat", destructive=True))
    async def delete_chat(chat_id: str) -> dict[str, Any]:
        """Permanently delete a chat together with its messages, labels and audience memberships.

        This cannot be undone. The contact (for a 1:1 chat) is kept; use
        delete_contact to remove a contact and its chat together.
        """
        await client.delete(f"/v1/chats/{seg(chat_id, 'Chat')}")
        return {"deleted": True, "chat_id": chat_id}

    @mcp.tool(annotations=rw("Report Chat", destructive=True))
    async def report_chat(chat_id: str) -> dict[str, Any]:
        """Report a chat for abuse (marks the chat as reported). Reporting cannot be undone."""
        result = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/report")
        return {"chat_id": result.get("chat_id", chat_id), "reported": bool(result.get("reported"))}

    @mcp.tool(annotations=rw("Set Chat Labels", destructive=True))
    async def set_chat_labels(chat_id: str, label_ids: list[str]) -> dict[str, Any]:
        """Replace the full set of labels on a chat with `label_ids`.

        This replaces, it does not add: to keep labels the chat already has,
        include them (see `label_ids` from get_chat). Pass an empty list to
        remove every label. Unknown label ids are rejected. Use list_labels for
        valid ids.
        """
        ids = require_ids(label_ids, "label_ids", allow_empty=True)
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/labels", {"label_ids": ids})
        return chat_view(chat)
