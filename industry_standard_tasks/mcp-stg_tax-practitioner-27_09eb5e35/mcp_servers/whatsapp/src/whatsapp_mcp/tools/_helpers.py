"""Shared helpers for the tool modules: annotations, compact views, lookups."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from whatsapp_mcp import client
from whatsapp_mcp.client import BackendError, seg

# ── Annotations ──────────────────────────────────────────────────────────────


def ro(title: str) -> ToolAnnotations:
    """Read-only tool: carries exactly ``title`` + ``readOnlyHint=True``."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def rw(title: str, *, destructive: bool) -> ToolAnnotations:
    """Write tool. ``destructive`` = may delete or overwrite existing data."""
    return ToolAnnotations(
        title=title,
        readOnlyHint=False,
        destructiveHint=destructive,
        openWorldHint=False,
    )


# ── Output shaping ───────────────────────────────────────────────────────────


def compact(value: Any) -> Any:
    """Drop ``None`` fields and shorten inline base64 data URLs (avatars, images)."""
    if isinstance(value, dict):
        return {k: compact(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [compact(v) for v in value]
    if isinstance(value, str) and value.startswith("data:") and len(value) > 160:
        head = value.split(",", 1)[0]
        return f"{head},<{len(value)} chars of inline data omitted>"
    return value


def pick(source: Optional[dict[str, Any]], *keys: str) -> dict[str, Any]:
    if not source:
        return {}
    return {k: source.get(k) for k in keys}


def contact_view(c: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not c:
        return None
    out = pick(
        c, "id", "jid", "phone_e164", "country_iso", "saved_name", "first_name", "last_name",
        "push_name", "about", "is_business", "is_blocked", "is_my_contact",
    )
    out["display_name"] = c.get("saved_name") or c.get("push_name") or c.get("phone_e164") or c.get("jid")
    return compact(out)


def chat_view(c: dict[str, Any]) -> dict[str, Any]:
    """Compact projection of the backend's ChatListItem."""
    out = pick(
        c, "id", "type", "title", "jid", "last_message_preview", "last_message_sender_prefix",
        "last_message_from_me", "last_message_type", "last_activity_at", "unread_count",
        "unread_mention_count", "marked_unread", "is_favorite", "is_pinned", "pin_order",
        "is_archived", "is_muted", "muted_until", "ephemeral_duration", "notes", "draft_text",
        "label_ids",
    )
    contact = c.get("contact")
    if contact:
        out["contact"] = pick(
            contact, "id", "jid", "phone_e164", "saved_name", "push_name", "is_blocked",
            "is_my_contact",
        )
    group = c.get("group")
    if group:
        out["group"] = pick(
            group, "subject", "member_count", "my_role", "who_can_send_messages",
            "who_can_edit_info", "who_can_add_members", "approve_new_members",
            "invite_via_link_enabled", "send_message_history", "ephemeral_duration", "member_jids",
        )
    if c.get("channel"):
        out["channel"] = c["channel"]
    if c.get("community"):
        out["community"] = pick(c["community"], "id", "name", "is_announcement", "is_member")
    return compact(out)


def jid_phone(jid: Optional[str]) -> Optional[str]:
    """'+<digits>' for a user JID ('<digits>@s.whatsapp.net'), else None."""
    digits = (jid or "").split("@", 1)[0]
    return f"+{digits}" if digits.isdigit() else None


async def people_index() -> dict[str, Any]:
    """Who is who by JID: the signed-in user and every saved or blocked contact."""
    me = await client.get("/v1/users/me")
    names: dict[str, str] = {}
    for c in [*await client.get("/v1/contacts"), *await client.get("/v1/contacts/blocked")]:
        if c.get("jid"):
            names[c["jid"]] = (
                c.get("saved_name") or c.get("push_name") or c.get("phone_e164") or c["jid"]
            )
    return {"my_jid": me.get("jid"), "names": names}


def reaction_view(r: dict[str, Any], people: Optional[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"reactor_jid": r.get("reactor_jid"), "emoji": r.get("emoji")}
    if people:
        jid = r.get("reactor_jid")
        mine = bool(jid) and jid == people.get("my_jid")
        out["from_me"] = mine
        out["reactor_name"] = (
            "You" if mine else people["names"].get(jid) or jid_phone(jid) or jid
        )
    return out


# message id -> chat id, learned from the backend's own responses. The backend has
# no single-message route, so this saves scanning every chat for an id the server
# has already seen. It is only ever a hint: find_message confirms it over HTTP
# and falls back to the scan.
_MESSAGE_CHAT: dict[str, str] = {}
_MESSAGE_CHAT_LIMIT = 200_000


def remember_message(message: dict[str, Any]) -> None:
    message_id = message.get("id") or message.get("message_id")
    chat_id = message.get("chat_id")
    if message_id and chat_id:
        if len(_MESSAGE_CHAT) >= _MESSAGE_CHAT_LIMIT:
            _MESSAGE_CHAT.clear()
        _MESSAGE_CHAT[str(message_id)] = str(chat_id)


def media_view(media: dict[str, Any]) -> dict[str, Any]:
    """The attachment's metadata; its bytes come from the attachment tools."""
    return pick(
        media, "media_type", "mimetype", "file_name", "file_length", "page_count", "caption",
        "width", "height", "seconds", "view_once", "url", "preview_url",
    )


def _quoted(target: dict[str, Any]) -> dict[str, Any]:
    """What a reply bubble shows of the message it answers."""
    media = target.get("media") or {}
    return {
        "message_id": target.get("id"),
        "chat_id": target.get("chat_id"),
        "from_me": target.get("from_me"),
        "sender_jid": target.get("sender_jid"),
        "sender_display_name": target.get("sender_display_name"),
        "timestamp": target.get("timestamp"),
        "type": target.get("type"),
        "text": target.get("text") or media.get("caption"),
        "file_name": media.get("file_name"),
        "deleted_for_everyone": True if target.get("deleted_for_everyone") else None,
    }


def reply_view(
    m: dict[str, Any], by_id: Optional[dict[str, dict[str, Any]]]
) -> Optional[dict[str, Any]]:
    """The quoted message of a reply, resolved the way the conversation shows it."""
    reply_id = m.get("reply_to_message_id")
    if not reply_id:
        return None
    target = (by_id or {}).get(reply_id)
    if target is not None:
        return _quoted(target)
    inline = m.get("reply_to_inline")
    if inline:
        # The quoted message lives in another chat ("Reply privately").
        return {
            "message_id": reply_id,
            "chat_id": inline.get("chat_id"),
            "author_name": inline.get("author_name"),
            "type": inline.get("kind"),
            "text": inline.get("text"),
        }
    return None


def message_view(
    m: dict[str, Any],
    by_id: Optional[dict[str, dict[str, Any]]] = None,
    people: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compact projection of the backend's MessageSchema.

    ``by_id`` (the messages of the same chat) resolves the message a reply
    quotes; ``people`` (from ``people_index``) names who reacted.
    """
    remember_message(m)
    out = pick(
        m, "id", "chat_id", "type", "from_me", "sender_jid", "sender_display_name", "timestamp",
        "status", "text", "reply_to_message_id", "is_forwarded", "edited_at", "pinned_at",
        "pin_expires_at", "starred_at",
    )
    if m.get("reply_to_message_id"):
        quoted = reply_view(m, by_id)
        if quoted:
            out["reply_to"] = quoted
    if m.get("mentions"):
        out["mentions"] = m["mentions"]
    if m.get("deleted_for_everyone"):
        out["deleted_for_everyone"] = True
    if m.get("broadcast"):
        out["broadcast"] = True
    if m.get("link_preview_disabled"):
        # Sent with the link-preview card dismissed: the bubble shows the link without a preview.
        out["link_preview_disabled"] = True
    if m.get("reactions"):
        out["reactions"] = [reaction_view(r, people) for r in m["reactions"]]
    media = m.get("media")
    if media:
        out["media"] = media_view(media)
    poll = m.get("poll")
    if poll:
        out["poll"] = {
            "question": poll.get("question"),
            "allow_multiple": poll.get("allow_multiple"),
            "options": [
                pick(o, "id", "idx", "text", "vote_count", "voter_jids")
                for o in poll.get("options", [])
            ],
        }
    if m.get("event"):
        out["event"] = m["event"]
    if m.get("contacts"):
        out["contacts"] = m["contacts"]
    if m.get("product"):
        out["product"] = pick(m["product"], "id", "name", "price", "sale_price", "currency")
    if m.get("cart"):
        out["cart"] = m["cart"]
    if m.get("status_reply"):
        out["status_reply"] = m["status_reply"]
    if m.get("forwarded_from"):
        out["forwarded_from"] = m["forwarded_from"]
    for extra in ("chat_title", "chat_type"):
        if m.get(extra):
            out[extra] = m[extra]
    return compact(out)


# ── Compact forms and paging ─────────────────────────────────────────────────

_CHAT_FLAGS = ("marked_unread", "is_pinned", "is_favorite", "is_archived", "is_muted")


def chat_row(c: dict[str, Any]) -> dict[str, Any]:
    """One chat as its row in the chat list shows it (the compact form of ``chat_view``).

    Same field names as ``chat_view``; a count that is 0, a flag that is off and
    an empty list are left out. Notes, the contact card and the group details
    are not part of the row: ``has_notes`` says the chat has notes.
    """
    out: dict[str, Any] = pick(
        c, "id", "type", "title", "last_message_preview", "last_message_sender_prefix",
    )
    if c.get("last_message_from_me"):
        out["last_message_from_me"] = True
    if c.get("last_message_type") not in (None, "text"):
        out["last_message_type"] = c["last_message_type"]
    out["last_activity_at"] = c.get("last_activity_at")
    for count in ("unread_count", "unread_mention_count"):
        if c.get(count):
            out[count] = c[count]
    for flag in _CHAT_FLAGS:
        if c.get(flag):
            out[flag] = True
    if c.get("draft_text"):
        out["draft_text"] = c["draft_text"]
    if c.get("label_ids"):
        out["label_ids"] = c["label_ids"]
    if (c.get("notes") or "").strip():
        out["has_notes"] = True
    return compact(out)


def message_row(m: dict[str, Any], people: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """One message as its bubble reads (the compact form of ``message_view``).

    Same field names as ``message_view``. Left out: the chat id (the same for
    the whole page), the sender's JID when the sender has a name, the delivery
    status, flags that are off, the copy of the message a reply quotes (its id
    stays), and of an attachment everything but its type, file name, caption,
    size and page count.
    """
    remember_message(m)
    mine = bool(m.get("from_me"))
    out: dict[str, Any] = {"id": m.get("id"), "timestamp": m.get("timestamp"), "from_me": mine}
    if not mine:
        if m.get("sender_display_name"):
            out["sender_display_name"] = m["sender_display_name"]
        elif m.get("sender_jid"):
            out["sender_jid"] = m["sender_jid"]
    if m.get("type") != "text":
        out["type"] = m.get("type")
    if m.get("text"):
        out["text"] = m["text"]
    if m.get("reply_to_message_id"):
        out["reply_to_message_id"] = m["reply_to_message_id"]
        inline = m.get("reply_to_inline")
        if inline:
            # The quoted message lives in another chat, so its id alone does not show it here.
            out["reply_to"] = compact({
                "message_id": m["reply_to_message_id"], "chat_id": inline.get("chat_id"),
                "author_name": inline.get("author_name"), "type": inline.get("kind"),
                "text": inline.get("text"),
            })
    for stamp in ("edited_at", "pinned_at", "starred_at"):
        if m.get(stamp):
            out[stamp] = m[stamp]
    for flag in ("is_forwarded", "deleted_for_everyone", "broadcast", "link_preview_disabled"):
        if m.get(flag):
            out[flag] = True
    if m.get("mentions"):
        out["mentions"] = m["mentions"]
    if m.get("reactions"):
        out["reactions"] = [
            {k: v for k, v in reaction_view(r, people).items() if k != "reactor_jid" or not people}
            for r in m["reactions"]
        ]
    media = m.get("media")
    if media:
        out["media"] = pick(media, "media_type", "file_name", "caption", "file_length", "page_count")
    full = message_view(m) if any(
        m.get(k) for k in ("poll", "event", "contacts", "product", "cart", "status_reply", "forwarded_from")
    ) else {}
    for rare in ("poll", "event", "contacts", "product", "cart", "status_reply", "forwarded_from"):
        if rare in full:
            out[rare] = full[rare]
    return compact(out)


# A group-invite link in a message's text, as the app's bubble recognises it.
_INVITE_LINK = re.compile(r"(?:https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{6,32})")
# At most this many different invite links are looked up for one tool call.
_INVITE_LOOKUPS = 25


def invite_code(m: dict[str, Any]) -> Optional[str]:
    """The invite code of a group-invite link in the message's text, if the bubble shows a card for it."""
    if m.get("link_preview_disabled") or m.get("deleted_for_everyone"):
        return None
    found = _INVITE_LINK.search(m.get("text") or "")
    return found.group(1) if found else None


async def add_invite_cards(pairs: list[tuple[dict[str, Any], dict[str, Any]]]) -> None:
    """Give each (message, its view) whose text carries a group-invite link the group it joins.

    The app draws such a message with a card naming the group (and a 'View
    group' action); a link no group uses gets no card. Looked up through the
    route the card itself calls.
    """
    codes = list(dict.fromkeys(c for raw, _ in pairs if (c := invite_code(raw))))[:_INVITE_LOOKUPS]
    if not codes:
        return

    async def lookup(code: str) -> Optional[dict[str, Any]]:
        try:
            return await client.get(f"/v1/invite-links/{seg(code, 'Invite link')}")
        except BackendError as exc:
            if exc.status == 404:
                return None
            raise

    found = dict(zip(codes, await asyncio.gather(*(lookup(c) for c in codes))))
    for raw, view in pairs:
        link = found.get(invite_code(raw) or "")
        if link:
            view["invite_link"] = {"group_chat_id": link.get("chat_id"), "group_name": link.get("group_name")}


def receipts_view(m: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Message info's "Read" / "Delivered" times of a message the signed-in user sent.

    The conversation shows only the ticks (``status``); the times are on the
    Message info panel, which is opened for one message at a time, so only
    get_message returns them.
    """
    if not m.get("from_me") or m.get("type") == "system":
        return None
    shown = {"read_at": m.get("read_at"), "delivered_at": m.get("delivered_at")}
    return compact(shown) or None


def utc_stamp(value: Any) -> Any:
    """A message time in the one form every tool gives it: ISO 8601 with its UTC offset.

    The app keeps times in UTC; its search route alone sends them without the
    offset, which would make the same message carry two different time strings.
    """
    if not isinstance(value, str) or "T" not in value:
        return value
    clock = value.split("T", 1)[1]
    if value.endswith("Z"):
        return value[:-1] + "+00:00"
    if "+" in clock or "-" in clock:
        return value
    return value + "+00:00"


def page_info(total: int, offset: int, returned: int) -> dict[str, Any]:
    """What tells a caller whether a list was cut: ``has_more`` and, if so, ``next_offset``."""
    end = offset + returned
    more = end < total
    info: dict[str, Any] = {"total": total, "returned": returned, "offset": offset, "has_more": more}
    if more:
        info["next_offset"] = end
    return info


def page_bounds(limit: int, offset: int, *, max_limit: int) -> tuple[int, int]:
    """(limit, offset) brought into range: 1..max_limit and 0 or more."""
    return max(1, min(int(limit), max_limit)), max(0, int(offset))


async def app_time() -> Optional[str]:
    """The app's own clock, as the backend reports it (None if it does not say)."""
    try:
        health = await client.get("/health")
    except ToolError:
        return None
    stamp = health.get("timestamp") if isinstance(health, dict) else None
    return utc_stamp(str(stamp)) if stamp else None


def chat_not_found(chat_id: str) -> ToolError:
    """The error for a chat id the app does not have, naming the tools that find one."""
    return ToolError(
        f"Chat '{chat_id}' not found. Chat ids come from list_chats, not from a person's name: "
        "list_chats(query='<name or phone>') finds a chat by its title or number, and "
        "search_messages finds a name that is only mentioned inside other chats."
    )


# ── Argument checks ──────────────────────────────────────────────────────────


def require_text(value: Optional[str], name: str, *, max_length: Optional[int] = None) -> str:
    """Trimmed non-empty string, or a ToolError naming the argument."""
    text = (value or "").strip()
    if not text:
        raise ToolError(f"'{name}' must not be empty.")
    if max_length is not None and len(text) > max_length:
        raise ToolError(f"'{name}' must be at most {max_length} characters (got {len(text)}).")
    return text


def require_ids(values: Optional[list[str]], name: str, *, allow_empty: bool = False) -> list[str]:
    """De-duplicated list of non-blank ids, order preserved."""
    cleaned = list(dict.fromkeys(v.strip() for v in (values or []) if v and v.strip()))
    if not cleaned and not allow_empty:
        raise ToolError(f"'{name}' must contain at least one id.")
    return cleaned


# ── Lookups ──────────────────────────────────────────────────────────────────


async def all_chats() -> list[dict[str, Any]]:
    """Every chat the UI can reach: active, archived and discoverable channels."""
    active = await client.get("/v1/chats", archived=False)
    archived = await client.get("/v1/chats", archived=True)
    seen = {c["id"] for c in active} | {c["id"] for c in archived}
    discover = [c for c in await client.get("/v1/channels/discover") if c["id"] not in seen]
    return [*active, *archived, *discover]


async def find_chat(chat_id: str) -> dict[str, Any]:
    """The ChatListItem for ``chat_id`` or a ToolError telling the agent where to look."""
    for chat in await all_chats():
        if chat["id"] == chat_id:
            return chat
    raise chat_not_found(chat_id)


async def find_contact(contact_id: str) -> dict[str, Any]:
    contacts = [*await client.get("/v1/contacts"), *await client.get("/v1/contacts/blocked")]
    for contact in contacts:
        if contact["id"] == contact_id:
            return contact
    raise ToolError(
        f"Contact '{contact_id}' not found. Use list_contacts to see valid contact ids."
    )


async def chat_messages(chat_id: str) -> list[dict[str, Any]]:
    messages = await client.get(f"/v1/chats/{seg(chat_id, 'Chat')}/messages")
    for message in messages:
        remember_message(message)
    return messages


async def locate_message(
    message_id: str, chat_id: Optional[str] = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """(message, every message of its chat) for ``message_id``.

    The backend has no single-message route, so the owning chat is ``chat_id``
    if given, else the chat this server last saw the id in, else found by
    reading the chats one by one.
    """
    if chat_id:
        try:
            messages = await chat_messages(chat_id)
        except BackendError as exc:
            if exc.status != 404:
                raise
            raise chat_not_found(chat_id) from exc
        for message in messages:
            if message["id"] == message_id:
                return message, messages
        raise ToolError(
            f"Message '{message_id}' not found in chat '{chat_id}'. "
            "Use list_messages to see the chat's message ids."
        )
    hint = _MESSAGE_CHAT.get(message_id)
    if hint:
        try:
            messages = await chat_messages(hint)
        except BackendError as exc:
            if exc.status != 404:
                raise
            messages = []
        for message in messages:
            if message["id"] == message_id:
                return message, messages
        _MESSAGE_CHAT.pop(message_id, None)
    for chat in await all_chats():
        if chat["id"] == hint:
            continue
        messages = await chat_messages(chat["id"])
        for message in messages:
            if message["id"] == message_id:
                return message, messages
    raise ToolError(
        f"Message '{message_id}' not found. Use list_messages or search_messages to find message ids."
    )


async def find_message(message_id: str, chat_id: Optional[str] = None) -> dict[str, Any]:
    """Full message payload for ``message_id`` (see ``locate_message``)."""
    return (await locate_message(message_id, chat_id))[0]
