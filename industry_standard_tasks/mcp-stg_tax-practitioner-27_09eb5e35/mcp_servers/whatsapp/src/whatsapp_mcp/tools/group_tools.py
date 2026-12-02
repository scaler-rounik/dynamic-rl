"""Group chats: create, membership, roles, subject/description, permissions."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import BackendError, seg
from whatsapp_mcp.tools._helpers import (
    all_chats,
    chat_view,
    compact,
    find_chat,
    require_ids,
    require_text,
    ro,
    rw,
    utc_stamp,
)


async def _post_group(body: dict[str, Any]) -> dict[str, Any]:
    """POST /chats/groups, explaining the one failure the backend reports as a bare 500."""
    try:
        return await client.post("/v1/chats/groups", body)
    except BackendError as exc:
        if exc.status < 500:
            raise
        # New group ids are derived from the backend clock ("grp_<milliseconds>"). When the
        # app runs with a frozen clock a second group gets the id of the first and the insert fails.
        stuck = [c for c in await all_chats() if re.fullmatch(r"grp_\d+", c["id"])]
        if not stuck:
            raise
        names = ", ".join(f"'{c.get('title')}' ({c['id']})" for c in stuck)
        raise ToolError(
            "The app could not create the group: it names new groups after its clock, the clock "
            f"is fixed in this environment, and that id is already used by {names}. Only one "
            "group created here can exist at a time, in the app's own screens as well. Another "
            "one can be created only after that group chat is deleted (delete_chat), which "
            "removes it for good — do that only if the existing group is not needed."
        ) from exc


async def _group(chat_id: str) -> dict[str, Any]:
    chat = await find_chat(chat_id)
    if chat.get("type") != "group":
        raise ToolError(f"Chat '{chat_id}' is a {chat.get('type')} chat, not a group.")
    return chat


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=rw("Create Group", destructive=False))
    async def create_group(
        subject: str,
        member_contact_ids: list[str],
        ephemeral_duration: Literal[0, 86400, 604800, 7776000] = 0,
        edit_group_info: bool = True,
        send_messages: bool = True,
        add_members: bool = True,
        invite_via_link: bool = False,
        approve_new_members: bool = False,
        send_message_history: bool = False,
    ) -> dict[str, Any]:
        """Create a new group chat owned by the signed-in user.

        `subject` is the group name; pass '' to have it derived from the
        members' first names ('Asha & Ben'). `member_contact_ids` are contact
        ids from list_contacts (at least one); unknown ids are rejected. The
        signed-in user is added automatically as the group owner.
        `ephemeral_duration` is the disappearing-messages timer in seconds
        (0 off, 86400 = 24h, 604800 = 7d, 7776000 = 90d). The permission
        switches say whether ordinary members (true) or only admins (false)
        may edit group info, send messages and add members, whether members
        may share the invite link, whether admins must approve new members,
        and whether members may send recent message history to people who
        join (`send_message_history`).
        """
        ids = require_ids(member_contact_ids, "member_contact_ids")
        known = {c["id"] for c in await client.get("/v1/contacts")}
        missing = [cid for cid in ids if cid not in known]
        if missing:
            raise ToolError(
                f"Unknown contact id(s): {', '.join(missing)}. Use list_contacts for valid ids."
            )
        subject_clean = (subject or "").strip()
        if len(subject_clean) > 128:
            raise ToolError("'subject' must be at most 128 characters.")
        chat = await _post_group(
            {
                "subject": subject_clean,
                "member_contact_ids": ids,
                "ephemeral_duration": ephemeral_duration,
                "permissions": {
                    "edit_group_info": edit_group_info,
                    "send_messages": send_messages,
                    "add_members": add_members,
                    "invite_via_link": invite_via_link,
                    "approve_new_members": approve_new_members,
                    "send_message_history": send_message_history,
                },
            },
        )
        return chat_view(chat)

    @mcp.tool(annotations=ro("List Group Members"))
    async def list_group_members(chat_id: str) -> dict[str, Any]:
        """List a group's members with their JID, display name, role ('owner', 'admin', 'member') and member tag.

        The signed-in user appears with `is_self=true` and name 'You'. Use the
        JIDs with remove_group_member and set_group_member_role.
        """
        await _group(chat_id)
        members = await client.get(f"/v1/chats/{seg(chat_id, 'Chat')}/members")
        return {
            "chat_id": chat_id,
            "total": len(members),
            "members": [
                compact(
                    {k: m.get(k) for k in ("user_jid", "name", "role", "is_self", "member_tag", "joined_at")}
                )
                for m in members
            ],
        }

    @mcp.tool(annotations=ro("List Group Member Changes"))
    async def list_group_member_changes(chat_id: str) -> dict[str, Any]:
        """List recent membership changes of a group: who was added, removed or left, and when."""
        await _group(chat_id)
        rows = await client.get(f"/v1/chats/{seg(chat_id, 'Chat')}/member-changes")
        return {
            "chat_id": chat_id,
            "total": len(rows),
            "changes": [
                compact({
                    "user_jid": r.get("user_jid"), "name": r.get("name"), "action": r.get("action"),
                    "happened_at": utc_stamp(r.get("happened_at")),
                })
                for r in rows
            ],
        }

    @mcp.tool(annotations=rw("Add Group Members", destructive=False))
    async def add_group_members(
        chat_id: str,
        contact_ids: Optional[list[str]] = None,
        contact_jids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Add one or more contacts to an existing group.

        Give the people as `contact_ids` (ids from list_contacts) and/or
        `contact_jids` ('<digits>@s.whatsapp.net'); at least one is needed, up
        to 100 per call. People already in the group are skipped. Each added
        member gets a 'You added <name>' notice in the conversation. Returns
        the JIDs actually added and the new member count.
        """
        jids = require_ids(contact_jids, "contact_jids", allow_empty=True)
        ids = require_ids(contact_ids, "contact_ids", allow_empty=True)
        if ids:
            by_id = {c["id"]: c for c in await client.get("/v1/contacts")}
            missing = [cid for cid in ids if cid not in by_id]
            if missing:
                raise ToolError(
                    f"Unknown contact id(s): {', '.join(missing)}. Use list_contacts for valid ids."
                )
            jids = list(dict.fromkeys([*[by_id[cid]["jid"] for cid in ids], *jids]))
        if not jids:
            raise ToolError("Pass at least one id in 'contact_ids' or one JID in 'contact_jids'.")
        if len(jids) > 100:
            raise ToolError("At most 100 members can be added per call.")
        bad = [j for j in jids if "@" not in j]
        if bad:
            raise ToolError(
                f"Not a JID: {', '.join(bad)}. JIDs look like '919876543210@s.whatsapp.net'; "
                "to add by contact id use 'contact_ids'."
            )
        result = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/members", {"contact_jids": jids})
        skipped = [j for j in jids if j not in result.get("added_jids", [])]
        return {
            "chat_id": chat_id,
            "added_jids": result.get("added_jids", []),
            "already_members": skipped,
            "member_count": result.get("member_count"),
        }

    @mcp.tool(annotations=rw("Remove Group Member", destructive=True))
    async def remove_group_member(chat_id: str, user_jid: str) -> dict[str, Any]:
        """Remove a member from a group. The signed-in user must be the group's owner or an admin.

        `user_jid` is the member's JID from list_group_members. The group owner
        cannot be removed, and you cannot remove yourself (use exit_group). A
        'You removed <name>' notice is added to the conversation.
        """
        result = await client.delete(f"/v1/chats/{seg(chat_id, 'Chat')}/members/{seg(user_jid, 'Group member')}")
        return {"chat_id": chat_id, **result}

    @mcp.tool(annotations=rw("Set Group Member Role", destructive=True))
    async def set_group_member_role(
        chat_id: str, user_jid: str, role: Literal["admin", "member"]
    ) -> dict[str, Any]:
        """Promote a group member to admin (`role='admin'`) or demote an admin to member (`role='member'`).

        The signed-in user must be the group's owner or an admin. `user_jid` is
        the member's JID from list_group_members. The group owner's role cannot
        be changed.
        """
        member = await client.patch(
            f"/v1/chats/{seg(chat_id, 'Chat')}/members/{seg(user_jid, 'Group member')}/role", {"role": role}
        )
        return compact(
            {"chat_id": chat_id, **{k: member.get(k) for k in ("user_jid", "name", "role", "is_self", "member_tag")}}
        )

    @mcp.tool(annotations=rw("Set My Group Member Tag", destructive=True))
    async def set_my_group_member_tag(chat_id: str, member_tag: str) -> dict[str, Any]:
        """Set the signed-in user's own member tag in a group (free text, at most 30 characters).

        Only your own tag can be set — never another member's. Pass an empty
        string to clear it. You must be a member of the group.
        """
        tag = (member_tag or "").strip()
        if len(tag) > 30:
            raise ToolError(f"'member_tag' must be at most 30 characters (got {len(tag)}).")
        result = await client.patch(
            f"/v1/chats/{seg(chat_id, 'Chat')}/members/me/tag", {"member_tag": tag}
        )
        return {"chat_id": chat_id, "member_tag": result.get("member_tag")}

    @mcp.tool(annotations=rw("Exit Group", destructive=True))
    async def exit_group(chat_id: str) -> dict[str, Any]:
        """Leave a group. The signed-in user is removed from the members and a 'You left' notice is posted.

        The chat and its history stay in the chat list (use delete_chat to
        remove it). Leaving a group you are no longer in is rejected.
        """
        result = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/exit")
        return {"chat_id": chat_id, "left": True, "member_count": result.get("member_count")}

    @mcp.tool(annotations=rw("Update Group Info", destructive=True))
    async def update_group_info(
        chat_id: str, subject: Optional[str] = None, description: Optional[str] = None
    ) -> dict[str, Any]:
        """Rename a group (`subject`) and/or change its `description`. Only the arguments you pass change.

        `subject` must be 1-128 characters; `description` at most 512, and an
        empty string clears it. You must be a member, and when the group only
        lets admins edit info you must be an admin.
        """
        body: dict[str, Any] = {}
        if subject is not None:
            body["subject"] = require_text(subject, "subject", max_length=128)
        if description is not None:
            if len(description) > 512:
                raise ToolError("'description' must be at most 512 characters.")
            body["description"] = description
        if not body:
            raise ToolError("Pass 'subject' and/or 'description'.")
        chat = await client.patch(f"/v1/chats/{seg(chat_id, 'Chat')}/group", body)
        return chat_view(chat)

    @mcp.tool(annotations=rw("Update Group Permissions", destructive=True))
    async def update_group_permissions(
        chat_id: str,
        edit_group_info: Optional[bool] = None,
        send_messages: Optional[bool] = None,
        add_members: Optional[bool] = None,
        invite_via_link: Optional[bool] = None,
        approve_new_members: Optional[bool] = None,
        send_message_history: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Change a group's permission switches. Only the switches you pass change.

        For `edit_group_info`, `send_messages` and `add_members`: true = all
        members may do it, false = only admins (stored as 'all' / 'admins').
        `invite_via_link`: whether members may share the invite link.
        `approve_new_members`: whether admins must approve people joining.
        `send_message_history`: whether members may send recent messages to
        people who join. A switch that changes may add a notice to the
        conversation.
        """
        body = {
            k: v
            for k, v in {
                "edit_group_info": edit_group_info,
                "send_messages": send_messages,
                "add_members": add_members,
                "invite_via_link": invite_via_link,
                "approve_new_members": approve_new_members,
                "send_message_history": send_message_history,
            }.items()
            if v is not None
        }
        if not body:
            raise ToolError("Pass at least one permission switch to change.")
        chat = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/permissions", body)
        return chat_view(chat)

    @mcp.tool(annotations=rw("Get Group Invite Link", destructive=False))
    async def get_group_invite_link(chat_id: str) -> dict[str, Any]:
        """Get a group's invite link (Group info > Invite to group via link).

        Returns the join link (`url`, 'chat.whatsapp.com/<code>'), its `code`
        and whether admins must approve people who join with it
        (`approve_new_members`). A group that has never had a link gets one
        now, as opening that screen in the app does; after that the same link
        is returned until it is reset (reset_group_invite_link). To share it,
        send it as a message (send_text_message) or put it in a chat's draft
        (set_chat_draft), as the screen's 'Send link via WhatsApp' does.
        """
        await _group(chat_id)
        return _invite(chat_id, await client.get(f"/v1/chats/{seg(chat_id, 'Chat')}/invite-link"))

    @mcp.tool(annotations=rw("Reset Group Invite Link", destructive=True))
    async def reset_group_invite_link(chat_id: str) -> dict[str, Any]:
        """Reset a group's invite link: a new link is made and the previous one stops working.

        As in the app, where Reset link sits on the invite-link screen, the
        current link is read first (and made, if the group never had one).
        Returns the new `url` and `code`, and the `previous_code` that no
        longer works. This cannot be undone.
        """
        await _group(chat_id)
        previous = await client.get(f"/v1/chats/{seg(chat_id, 'Chat')}/invite-link")
        link = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/invite-link/reset")
        return {**_invite(chat_id, link), "previous_code": previous.get("code")}


def _invite(chat_id: str, link: dict[str, Any]) -> dict[str, Any]:
    return {
        "chat_id": chat_id,
        "url": link.get("url"),
        "code": link.get("code"),
        "approve_new_members": bool(link.get("approve_new_members")),
    }
