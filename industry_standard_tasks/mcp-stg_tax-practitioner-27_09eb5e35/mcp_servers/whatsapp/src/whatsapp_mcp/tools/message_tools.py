"""Conversation messages: read, search, send, react, pin, star, delete, report, forward."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import BackendError, seg
from whatsapp_mcp.tools._helpers import (
    add_invite_cards,
    all_chats,
    chat_messages,
    chat_not_found,
    find_message,
    locate_message,
    message_row,
    message_view,
    page_bounds,
    page_info,
    people_index,
    receipts_view,
    remember_message,
    require_ids,
    require_text,
    ro,
    rw,
    utc_stamp,
)

# The conversation header shows at most this many pinned messages; pinning one
# more replaces the oldest (the UI confirms, then unpins it and pins the new one).
MESSAGE_PIN_LIMIT = 3
# The most hits the app's search route gives for one query, whatever is asked of it.
APP_SEARCH_MAX = 200


def _like(needle: str) -> re.Pattern[str]:
    """The app's text match (SQL LIKE '%needle%': ASCII case-insensitive, % and _ wildcards)."""
    body = "".join(".*" if ch == "%" else "." if ch == "_" else re.escape(ch) for ch in needle)
    return re.compile(body, re.IGNORECASE | re.ASCII | re.DOTALL)


async def _every_text_hit(needle: str) -> list[dict[str, Any]]:
    """Every message the app's search matches, read chat by chat.

    The search route stops at ``APP_SEARCH_MAX`` hits and has no way to ask
    for the rest; the conversations themselves hold all of them. Used only
    when the route returned its maximum.
    """
    listed = [
        *await client.get("/v1/chats", archived=False),
        *await client.get("/v1/chats", archived=True),
    ]
    chats = [c for c in listed if c.get("type") != "channel"]
    pattern = _like(needle)
    histories = await asyncio.gather(*(chat_messages(c["id"]) for c in chats))
    hits: list[dict[str, Any]] = []
    for chat, messages in zip(chats, histories):
        group = chat.get("type") == "group"
        for m in messages:
            if not m.get("text") or not pattern.search(m["text"]):
                continue
            hits.append({
                "message_id": m["id"],
                "chat_id": chat["id"],
                "chat_title": chat.get("title"),
                "chat_type": chat.get("type"),
                "sender_display_name": (
                    m.get("sender_display_name") if group and not m.get("from_me") else None
                ),
                "from_me": bool(m.get("from_me")),
                "timestamp": m.get("timestamp"),
                "text": m["text"],
            })
    return hits


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Messages"))
    async def list_messages(
        chat_id: str,
        limit: int = 50,
        offset: int = 0,
        message_type: Optional[str] = None,
        from_me: Optional[bool] = None,
        contains: Optional[str] = None,
        pinned_only: bool = False,
        starred_only: bool = False,
        my_reactions_only: bool = False,
        compact: bool = False,
    ) -> dict[str, Any]:
        """Read the messages of one chat (1:1 or group), oldest first — the conversation history.

        Returns the newest `limit` messages (default 50, max 500); `offset`
        skips that many of the newest to page further back. `total` is the
        number of messages that match, `has_more` says whether older ones
        remain and `next_offset` is the `offset` that returns them, so the
        whole history of a long chat is read by following `next_offset` until
        `has_more` is false. Optional filters: `message_type` ('text',
        'image', 'video', 'document', 'audio', 'poll', 'event', 'contact',
        'product', 'system', ...), `from_me` (true = only messages the
        signed-in user sent, false = only received ones), `contains`
        (case-insensitive match on the text, or on an attachment's caption or
        file name; `query` is accepted as another name for it), `pinned_only`
        (the messages pinned in this chat), `starred_only`, and
        `my_reactions_only` (messages the signed-in user has reacted to) — use
        these three instead of paging through a long chat to find the message
        to unpin, unstar or remove a reaction from.

        Each message has its id, sender (`from_me`, `sender_jid`, and
        `sender_display_name` for a message received from a saved contact),
        timestamp, text, and when present: `reply_to` (the quoted message a
        reply answers: its id, sender and text), `reactions` (emoji with
        `reactor_jid`, `reactor_name` and `from_me`), `mentions`,
        pin/star/edit times, `is_forwarded`, `deleted_for_everyone`, poll
        options (with option ids and idx), event details, shared contacts or
        product, `invite_link` (the group a chat.whatsapp.com link in the text
        joins: group_chat_id, group_name, as the bubble's card shows it), and
        `media` for an attachment (photo, document, voice note: type, file
        name, size, caption). `media` is the attachment's
        description only — read_message_attachment(message_id) returns what the
        file says (text of a PDF, cells of a spreadsheet, the picture itself)
        and get_message_attachment(message_id) its bytes.

        A message is about 0.2 KB plus its text, so a long chat read 500 at a
        time is large. `compact=true` returns the same messages in about 60%
        of the size, with the same field names: id, timestamp, from_me,
        sender_display_name (received messages), text, `type` when it is not
        'text', and only what is set of reply_to_message_id, edit/pin/star
        times, is_forwarded, deleted_for_everyone, mentions, reactions (emoji
        and who), `media` (type, file name, caption, size, pages), invite_link
        and poll / event / contact-card details. It leaves out chat_id, sender_jid,
        delivery status, the copy of the message a reply quotes and an
        attachment's URL, MIME type and dimensions; get_message(message_id) or
        the default form returns them.

        Messages are ordered by their stored timestamp, so a message you have
        just sent is not always the last one listed; confirm it with the id the
        send tool returned (get_message). When `message_type` or `contains`
        leaves no message, `hint` says which types the chat has, or where
        else to search.
        """
        try:
            messages = await chat_messages(chat_id)
        except BackendError as exc:
            if exc.status != 404:
                raise
            raise chat_not_found(chat_id) from exc
        by_id = {m["id"]: m for m in messages}
        types_present = sorted({str(m.get("type")) for m in messages if m.get("type")})
        if message_type:
            messages = [m for m in messages if m.get("type") == message_type]
        if from_me is not None:
            messages = [m for m in messages if bool(m.get("from_me")) == from_me]
        if contains and contains.strip():
            needle = contains.strip().lower()

            def mentions_it(m: dict[str, Any]) -> bool:
                media = m.get("media") or {}
                return any(
                    needle in (value or "").lower()
                    for value in (m.get("text"), media.get("caption"), media.get("file_name"))
                )

            messages = [m for m in messages if mentions_it(m)]
        if pinned_only:
            messages = [m for m in messages if m.get("pinned_at")]
        if starred_only:
            messages = [m for m in messages if m.get("starred_at")]
        if my_reactions_only:
            my_jid = (await client.get("/v1/users/me")).get("jid")
            messages = [
                m for m in messages
                if any(r.get("reactor_jid") == my_jid for r in m.get("reactions") or [])
            ]
        total = len(messages)
        limit, offset = page_bounds(limit, offset, max_limit=500)
        end = max(0, total - offset)
        window = messages[max(0, end - limit):end]
        people = await people_index() if any(m.get("reactions") for m in window) else None
        result: dict[str, Any] = {"chat_id": chat_id, **page_info(total, offset, len(window))}
        if not total and by_id:
            # The chat has messages and the filters left none: say which filter, not just "0".
            if message_type and message_type not in types_present:
                result["hint"] = (
                    f"This chat has no message of type '{message_type}'. Types it has: "
                    f"{', '.join(types_present)}."
                )
            elif contains and contains.strip():
                result["hint"] = (
                    f"No message in this chat contains '{contains.strip()}' in its text or in an "
                    "attachment's caption or file name (with the other filters given). "
                    "search_messages(query=...) looks in every chat; read_message_attachment "
                    "returns what a file says."
                )
        if compact:
            result["compact"] = True
            result["messages"] = [message_row(m, people) for m in window]
        else:
            result["messages"] = [message_view(m, by_id, people) for m in window]
        await add_invite_cards(list(zip(window, result["messages"])))
        return result

    @mcp.tool(annotations=ro("Search Messages"))
    async def search_messages(query: str, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        """Search messages across all 1:1 and group chats (channels are not searched).

        Case-insensitive substring match, newest first, on the text of messages
        (the app's own search) and also on the caption and file name of
        attached photos, videos and documents, which the app's search box does
        not look at. Each hit gives message_id, chat_id, chat_title, sender,
        timestamp and text; a hit found on an attachment also has
        `media_type`, `file_name`, `caption` and `matched_on`
        ('attachment_caption' or 'attachment_file_name').

        `total` is how many messages match in all. At most `limit` hits are
        returned (1–200, default 50), starting at `offset`; `has_more` says
        whether the list was cut and `next_offset` is the `offset` of the next
        page, so every match can be reached. To read the matches of one chat
        in their conversation, use list_messages(chat_id, contains=...). The
        search does not look inside files: read_message_attachment returns
        what a file says. When nothing matches, `hint` says where else to
        look.
        """
        needle = require_text(query, "query", max_length=200)
        cap, skip = page_bounds(limit, offset, max_limit=200)
        hits = await client.get("/v1/messages/search", q=needle, limit=APP_SEARCH_MAX)
        if len(hits) >= APP_SEARCH_MAX:
            # The route gave its maximum, so older matches were cut off: read them from the chats.
            hits = await _every_text_hit(needle)
        found = [
            {
                k: h.get(k)
                for k in (
                    "message_id", "chat_id", "chat_title", "chat_type",
                    "sender_display_name", "from_me", "timestamp", "text",
                )
                if h.get(k) is not None
            }
            for h in hits
        ]
        # Captions and file names live on the attachment, where the app's search
        # does not look; the app's Media view lists every attachment in one call.
        seen = {h.get("message_id") for h in hits}
        lowered = needle.lower()
        for m in await client.get("/v1/messages/all-media"):
            media = m.get("media")
            if not media or m["id"] in seen or m.get("chat_type") not in ("individual", "group"):
                continue
            if lowered in (media.get("caption") or "").lower():
                matched_on = "attachment_caption"
            elif lowered in (media.get("file_name") or "").lower():
                matched_on = "attachment_file_name"
            else:
                continue
            entry = {
                "message_id": m["id"],
                "chat_id": m.get("chat_id"),
                "chat_title": m.get("chat_title"),
                "chat_type": m.get("chat_type"),
                "sender_display_name": m.get("sender_display_name"),
                "from_me": m.get("from_me"),
                "timestamp": m.get("timestamp"),
                "text": m.get("text"),
                "media_type": media.get("media_type"),
                "file_name": media.get("file_name"),
                "caption": media.get("caption"),
                "matched_on": matched_on,
            }
            found.append({k: v for k, v in entry.items() if v is not None})
        for hit in found:
            if hit.get("timestamp"):
                hit["timestamp"] = utc_stamp(hit["timestamp"])
            remember_message(hit)
        found.sort(key=lambda h: str(h.get("timestamp") or ""), reverse=True)
        window = found[skip:skip + cap]
        result: dict[str, Any] = page_info(len(found), skip, len(window))
        if not found:
            result["hint"] = (
                f"No message text, attachment caption or file name contains '{needle}'. The "
                "match is on that exact run of characters (any letter case): try one word or a "
                "shorter part of it. Chat and contact names are searched by "
                "list_chats(query=...) and list_contacts(query=...); what a file says is read "
                "with read_message_attachment."
            )
        result["hits"] = window
        return result

    @mcp.tool(annotations=ro("Get Message"))
    async def get_message(message_id: str, chat_id: Optional[str] = None) -> dict[str, Any]:
        """Get one message by id, with what list_messages shows for it: the quoted message of a
        reply, reactions and who made them, pin/star state, attachment description, poll
        options or event details.

        For a message the signed-in user sent it also gives what the app's Message info
        panel shows: `receipts` with `read_at` and `delivered_at`, the times it was read and
        delivered (the conversation itself shows only the ticks, `status`).

        `chat_id` is optional; pass it when known to make the lookup faster.
        """
        message, siblings = await locate_message(message_id, chat_id)
        people = await people_index() if message.get("reactions") else None
        out = message_view(message, {m["id"]: m for m in siblings}, people)
        await add_invite_cards([(message, out)])
        receipts = receipts_view(message)
        if receipts:
            out["receipts"] = receipts
        return out

    @mcp.tool(annotations=ro("List Starred Messages"))
    async def list_starred_messages() -> dict[str, Any]:
        """List every starred message across all chats, most recently starred first."""
        rows = await client.get("/v1/messages/starred")
        return {"total": len(rows), "messages": [message_view(m) for m in rows]}

    @mcp.tool(annotations=rw("Send Text Message", destructive=False))
    async def send_text_message(
        chat_id: str,
        text: str,
        reply_to_message_id: Optional[str] = None,
        suppress_link_preview: bool = False,
    ) -> dict[str, Any]:
        """Send a plain text message from the signed-in user to a chat.

        `text` must be 1–8000 characters after trimming. `reply_to_message_id`
        optionally quotes an existing message (it may live in another chat).
        `suppress_link_preview=true` sends a message that contains a link
        without its preview card, as dismissing the card in the composer does
        (the message then carries `link_preview_disabled`). The chat's preview
        and last-activity time are updated and any saved draft on the chat is
        cleared. To message someone without a chat yet, first call
        start_chat_with_contact or start_chat_with_phone.
        """
        body_text = require_text(text, "text", max_length=8000)
        body: dict[str, Any] = {"text": body_text, "reply_to_message_id": reply_to_message_id or None}
        if suppress_link_preview:
            body["suppress_link_preview"] = True
        message = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/messages", body)
        if suppress_link_preview:
            # The route stores the flag as asked but leaves it out of its answer (it reads back
            # from the conversation), so the result says what was stored.
            message = {**message, "link_preview_disabled": True}
        return message_view(message)

    @mcp.tool(annotations=rw("React to Message", destructive=True))
    async def react_to_message(message_id: str, emoji: str) -> dict[str, Any]:
        """Add the signed-in user's emoji reaction to a message.

        Each user has at most one reaction per message, so reacting again
        replaces the previous emoji. `emoji` must be a non-empty emoji such as
        '👍'. Use remove_message_reaction to clear it.
        """
        value = require_text(emoji, "emoji", max_length=16)
        reactions = await client.post(
            f"/v1/messages/{seg(message_id, 'Message')}/reaction", {"emoji": value}
        )
        return {"message_id": message_id, "reactions": reactions}

    @mcp.tool(annotations=rw("Remove Message Reaction", destructive=True))
    async def remove_message_reaction(message_id: str) -> dict[str, Any]:
        """Remove the signed-in user's own reaction from a message (others' reactions stay)."""
        reactions = await client.delete(f"/v1/messages/{seg(message_id, 'Message')}/reaction")
        return {"message_id": message_id, "reactions": reactions}

    @mcp.tool(annotations=rw("Pin Message", destructive=True))
    async def pin_message(
        message_id: str, duration: Literal["24h", "7d", "30d"] = "7d"
    ) -> dict[str, Any]:
        """Pin a message to the top of its conversation.

        `duration` is how long it stays pinned: '24h', '7d' (default) or '30d'.
        A conversation shows at most 3 pinned messages: when 3 are already
        pinned, the oldest pin is removed to make room, as the app does (the
        result names it in `replaced_message_id`). Re-pinning a pinned message
        just restarts its duration.
        """
        target = await find_message(message_id)
        replaced: Optional[str] = None
        if not target.get("pinned_at"):
            pinned = sorted(
                (m for m in await chat_messages(target["chat_id"]) if m.get("pinned_at")),
                key=lambda m: m.get("pinned_at") or "",
            )
            if len(pinned) >= MESSAGE_PIN_LIMIT:
                replaced = pinned[0]["id"]
                await client.delete(f"/v1/messages/{seg(replaced, 'Message')}/pin")
        result = await client.post(f"/v1/messages/{seg(message_id, 'Message')}/pin", {"duration": duration})
        if replaced:
            result["replaced_message_id"] = replaced
        return result

    @mcp.tool(annotations=rw("Unpin Message", destructive=True))
    async def unpin_message(message_id: str) -> dict[str, Any]:
        """Unpin a message from its conversation (clears its pin time and expiry)."""
        return await client.delete(f"/v1/messages/{seg(message_id, 'Message')}/pin")

    @mcp.tool(annotations=rw("Star Message", destructive=True))
    async def star_message(message_id: str) -> dict[str, Any]:
        """Star a message so it appears in the Starred messages list."""
        return await client.post(f"/v1/messages/{seg(message_id, 'Message')}/star")

    @mcp.tool(annotations=rw("Unstar Message", destructive=True))
    async def unstar_message(message_id: str) -> dict[str, Any]:
        """Remove the star from one message, so it leaves the Starred messages list."""
        return await client.delete(f"/v1/messages/{seg(message_id, 'Message')}/star")

    @mcp.tool(annotations=rw("Unstar All Messages", destructive=True))
    async def unstar_all_messages() -> dict[str, Any]:
        """Remove the star from every starred message in every chat. Returns how many were unstarred."""
        # The backend's bulk route (DELETE /messages/starred) is shadowed by
        # DELETE /messages/{message_id} and never runs, so each starred message
        # is unstarred through its own route — the same end state.
        #
        # The Starred list leaves out deleted-for-everyone placeholders (which
        # keep their star), so every chat is read as well.
        ids: dict[str, None] = {m["id"]: None for m in await client.get("/v1/messages/starred")}
        for chat in await all_chats():
            for m in await chat_messages(chat["id"]):
                if m.get("starred_at"):
                    ids[m["id"]] = None
        for mid in ids:
            await client.delete(f"/v1/messages/{seg(mid, 'Message')}/star")
        return {"unstarred": len(ids)}

    @mcp.tool(annotations=rw("Delete Message for Everyone", destructive=True))
    async def delete_message_for_everyone(message_id: str) -> dict[str, Any]:
        """Delete a message for everyone: it stays in the chat as a 'This message was deleted' placeholder.

        The text is erased, the message is unpinned, and if it was the chat's
        latest message the chat preview changes to the deleted notice. This
        cannot be undone. (The app offers this for messages the signed-in user
        sent.)
        """
        await client.delete(f"/v1/messages/{seg(message_id, 'Message')}", scope="everyone")
        return {"message_id": message_id, "deleted_for_everyone": True}

    @mcp.tool(annotations=rw("Report Message", destructive=True))
    async def report_message(message_id: str) -> dict[str, Any]:
        """Report an incoming message to WhatsApp (marks the message as reported).

        Only messages received from someone else can be reported; a message
        sent by the signed-in user is rejected. Reporting twice is harmless.
        """
        target = await find_message(message_id)
        if target.get("from_me"):
            raise ToolError(
                f"Message '{message_id}' was sent by the signed-in user; only incoming "
                "messages can be reported."
            )
        await client.post(f"/v1/messages/{seg(message_id, 'Message')}/report")
        return {"message_id": message_id, "reported": True}

    @mcp.tool(annotations=rw("Forward Messages", destructive=False))
    async def forward_messages(
        message_ids: list[str], target_chat_ids: list[str]
    ) -> dict[str, Any]:
        """Forward one or more messages into one or more chats.

        Each target chat receives a copy of every message (in the order given),
        sent by the signed-in user and marked as forwarded. Up to 100 messages
        and 20 target chats per call. Only text and media messages (image,
        video, document, audio) can be forwarded; polls, events, contact cards
        and products are skipped. To forward to a contact with no chat yet,
        create the chat first with start_chat_with_contact.
        """
        ids = require_ids(message_ids, "message_ids")
        targets = require_ids(target_chat_ids, "target_chat_ids")
        if len(ids) > 100:
            raise ToolError("'message_ids' accepts at most 100 messages per call.")
        if len(targets) > 20:
            raise ToolError("'target_chat_ids' accepts at most 20 chats per call.")
        sources = {mid: await find_message(mid) for mid in ids}
        forwardable = {"text", "image", "video", "document", "audio"}
        skipped = [mid for mid, m in sources.items() if m.get("type") not in forwardable]
        if len(skipped) == len(ids):
            raise ToolError(
                "None of the given messages can be forwarded: only text and media messages "
                f"are forwardable (got types {sorted({m.get('type') for m in sources.values()})})."
            )
        existing = {c["id"] for c in await all_chats()}
        unknown = [t for t in targets if t not in existing]
        if unknown:
            raise ToolError(
                f"Unknown target chat id(s): {', '.join(unknown)}. Use list_chats for valid ids."
            )
        result = await client.post(
            "/v1/messages/forward", {"message_ids": ids, "target_chat_ids": targets}
        )
        return {
            "forwarded_message_ids": [mid for mid in ids if mid not in skipped],
            "skipped_message_ids": skipped,
            "target_chat_ids": result.get("target_chat_ids", targets),
        }

    @mcp.tool(annotations=rw("Send Contact Cards", destructive=False))
    async def send_contact_cards(
        chat_id: str, contact_ids: list[str], include_self: bool = False
    ) -> dict[str, Any]:
        """Share one or more saved contacts into a chat as a single contact-card message.

        `contact_ids` are ids from list_contacts, in the order to share them
        (1–50). `include_self=true` also shares the signed-in user's own card,
        first. Each card carries the contact's name, phone number, JID and
        photo as they are at send time.
        """
        ids = require_ids(contact_ids, "contact_ids", allow_empty=include_self)
        contacts = {c["id"]: c for c in await client.get("/v1/contacts")}
        missing = [cid for cid in ids if cid not in contacts]
        if missing:
            raise ToolError(
                f"Unknown contact id(s): {', '.join(missing)}. Use list_contacts for valid ids "
                "(blocked contacts cannot be shared)."
            )
        cards: list[dict[str, Any]] = []
        if include_self:
            me = await client.get("/v1/users/me")
            cards.append(
                {
                    "contact_jid": me.get("jid"),
                    "display_name": me.get("push_name") or me.get("verified_name")
                    or me.get("phone_e164") or me.get("jid"),
                    "phone_e164": me.get("phone_e164"),
                    "profile_picture_url": me.get("profile_picture_url"),
                }
            )
        for cid in ids:
            c = contacts[cid]
            cards.append(
                {
                    "contact_jid": c.get("jid"),
                    "display_name": c.get("saved_name") or c.get("push_name")
                    or c.get("phone_e164") or c.get("jid"),
                    "phone_e164": c.get("phone_e164"),
                    "profile_picture_url": c.get("profile_picture_url"),
                }
            )
        if not cards:
            raise ToolError("'contact_ids' must contain at least one id.")
        if len(cards) > 50:
            raise ToolError("At most 50 contact cards can be shared in one message.")
        message = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/contacts", {"contacts": cards})
        return message_view(message)

    @mcp.tool(annotations=rw("Send Catalogue Products", destructive=False))
    async def send_catalogue_products(chat_id: str, product_ids: list[str]) -> dict[str, Any]:
        """Send catalogue products to a chat, one product message per id, in the order given.

        `product_ids` are ids from list_catalogue_products (1–30 per call).
        Unknown product ids are rejected and nothing is sent.
        """
        ids = [p.strip() for p in (product_ids or []) if p and p.strip()]
        if not ids:
            raise ToolError("'product_ids' must contain at least one id.")
        if len(ids) > 30:
            raise ToolError("'product_ids' accepts at most 30 products per call.")
        messages = await client.post(
            f"/v1/chats/{seg(chat_id, 'Chat')}/messages/products", {"product_ids": ids}
        )
        return {
            "chat_id": chat_id,
            "sent": len(messages),
            "messages": [message_view(m) for m in messages],
        }
