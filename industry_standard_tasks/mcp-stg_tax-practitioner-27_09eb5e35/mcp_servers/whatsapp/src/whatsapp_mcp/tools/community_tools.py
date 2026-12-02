"""Communities: browse, join/exit groups, suggest groups, leave, message members."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import compact, require_ids, require_text, ro, rw


def _group(g: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not g:
        return None
    return compact(
        {
            k: g.get(k)
            for k in (
                "id", "name", "description", "chat_id", "is_announcement", "is_member",
                "is_suggested", "is_cancelled", "member_count", "last_message_preview",
                "last_activity_at", "unread_count",
            )
        }
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Communities"))
    async def list_communities() -> dict[str, Any]:
        """List the communities the signed-in user is a member of, with their groups.

        Each community has its id, name, description and its groups split into
        `announcement` (the announcement group), `member_groups` (groups you
        are in), `joinable_groups` (groups you can join) and `suggested_groups`
        (groups you proposed that await admin approval; cancelled ones are
        flagged `is_cancelled`). Every group has an id (cg_...) and, when it
        opens as a conversation, a `chat_id`.
        """
        communities = await client.get("/v1/communities")
        return {
            "total": len(communities),
            "communities": [
                compact(
                    {
                        "id": c.get("id"),
                        "name": c.get("name"),
                        "description": c.get("description"),
                        "announcement": _group(c.get("announcement")),
                        "member_groups": [_group(g) for g in c.get("member_groups", [])],
                        "joinable_groups": [_group(g) for g in c.get("joinable_groups", [])],
                        "suggested_groups": [_group(g) for g in c.get("suggested_groups", [])],
                    }
                )
                for c in communities
            ],
        }

    @mcp.tool(annotations=ro("Get Community"))
    async def get_community(community_id: str) -> dict[str, Any]:
        """Get a community's details: description, creator, group count, its members and its admins.

        Members carry the member id needed by open_chat_with_community_member
        (`is_self=true` marks the signed-in user). Works also for a community
        you have exited but not deleted.
        """
        detail = await client.get(f"/v1/communities/{seg(community_id, 'Community')}")
        admins = await client.get(f"/v1/communities/{seg(community_id, 'Community')}/admins")
        return compact(
            {
                **{
                    k: detail.get(k)
                    for k in (
                        "id", "name", "description", "group_count", "created_by_name",
                        "created_at", "announcement_chat_id",
                    )
                },
                "members": [
                    {k: m.get(k) for k in ("id", "name", "about", "role", "is_self")}
                    for m in detail.get("members", [])
                ],
                "admins": [
                    {k: a.get(k) for k in ("id", "name", "phone_e164", "about", "jid")}
                    for a in admins
                ],
            }
        )

    @mcp.tool(annotations=rw("Join Community Group", destructive=True))
    async def join_community_group(community_id: str, group_id: str) -> dict[str, Any]:
        """Join a group of a community (moves it from 'Groups you can join' to 'Groups you're in').

        `group_id` is the community group id (cg_...) from list_communities.
        If the group has no conversation yet one is created, with a 'You
        joined' notice. The announcement group cannot be joined this way.
        Joining a group you are already in changes nothing.
        """
        group = await client.post(
            f"/v1/communities/{seg(community_id, 'Community')}/groups/{seg(group_id, 'Group')}/join"
        )
        return _group(group) or {}

    @mcp.tool(annotations=rw("Exit Community Group", destructive=True))
    async def exit_community_group(
        community_id: str, group_id: str, mode: Literal["exit", "delete"] = "exit"
    ) -> dict[str, Any]:
        """Exit a group of a community (moves it back to 'Groups you can join').

        `mode='exit'` (default) keeps the group's conversation as read-only
        history with a 'You left' notice. `mode='delete'` ('Exit and delete for
        me') also deletes that conversation and its messages. The announcement
        group cannot be exited.
        """
        group = await client.post(
            f"/v1/communities/{seg(community_id, 'Community')}/groups/{seg(group_id, 'Group')}/exit", mode=mode
        )
        return _group(group) or {}

    @mcp.tool(annotations=rw("Suggest Existing Groups for Community", destructive=False))
    async def suggest_existing_groups_for_community(
        community_id: str, chat_ids: list[str]
    ) -> dict[str, Any]:
        """Add existing group chats to a community ('Add existing group').

        `chat_ids` are ids of group chats from list_chats (filter 'groups').
        When the signed-in user is an admin of the community (get_community:
        the member with `is_self=true` has role 'admin'), each group joins the
        community at once, as in the app: the community's announcement group
        gets 'Group "<name>" was added' and the group itself 'You added this
        group to the community: <community>'. Otherwise each becomes a pending
        suggestion awaiting admin approval. Chats that are not groups are
        rejected; groups already in the community are skipped. Returns the
        groups `added` and `suggested`.
        """
        ids = require_ids(chat_ids, "chat_ids")
        groups = {c["id"] for c in await client.get("/v1/chats", filter="groups")}
        groups |= {
            c["id"] for c in await client.get("/v1/chats", archived=True, filter="groups")
        }
        not_groups = [cid for cid in ids if cid not in groups]
        if not_groups:
            raise ToolError(
                f"Not a group chat: {', '.join(not_groups)}. Use list_chats with filter='groups'."
            )
        created = await client.post(
            f"/v1/communities/{seg(community_id, 'Community')}/groups/suggest", {"chat_ids": ids}
        )
        suggested = {g.get("chat_id") for g in created}
        skipped = [cid for cid in ids if cid not in suggested]
        if not created:
            raise ToolError(
                "Nothing was suggested: every given group already belongs to this community."
            )
        return {
            "community_id": community_id,
            "added": [_group(g) for g in created if not g.get("is_suggested")],
            "suggested": [_group(g) for g in created if g.get("is_suggested")],
            "already_in_community_chat_ids": skipped,
        }

    @mcp.tool(annotations=rw("Suggest New Community Group", destructive=False))
    async def suggest_new_community_group(
        community_id: str, name: str, description: Optional[str] = None
    ) -> dict[str, Any]:
        """Propose a brand-new group for a community ('Create new group').

        `name` is required (max 128 characters); `description` is optional (max
        512). The suggestion has no conversation yet and waits for admin
        approval. Returns the new suggestion with its group id.
        """
        body = {
            "name": require_text(name, "name", max_length=128),
            "description": (description or "").strip() or None,
        }
        if body["description"] and len(body["description"]) > 512:
            raise ToolError("'description' must be at most 512 characters.")
        group = await client.post(
            f"/v1/communities/{seg(community_id, 'Community')}/groups/suggest-new", body
        )
        return _group(group) or {}

    @mcp.tool(annotations=rw("Withdraw Community Group Suggestion", destructive=True))
    async def withdraw_community_group_suggestion(
        community_id: str, group_id: str
    ) -> dict[str, Any]:
        """Withdraw a group suggestion you made that is still pending.

        `group_id` is the suggested group's id from list_communities
        (`suggested_groups`). The suggestion is kept and marked cancelled. A
        group that is not a pending suggestion is rejected.
        """
        group = await client.delete(
            f"/v1/communities/{seg(community_id, 'Community')}/groups/{seg(group_id, 'Group')}/suggestion"
        )
        return _group(group) or {}

    @mcp.tool(annotations=rw("Exit Community", destructive=True))
    async def exit_community(community_id: str) -> dict[str, Any]:
        """Exit a community but keep it on this device ('Exit community').

        The community leaves list_communities; its announcement chat stays
        readable with a 'no longer a member' note. Use delete_community to
        remove it entirely.
        """
        await client.delete(f"/v1/communities/{seg(community_id, 'Community')}", mode="exit")
        return {"community_id": community_id, "is_member": False}

    @mcp.tool(annotations=rw("Delete Community", destructive=True))
    async def delete_community(community_id: str) -> dict[str, Any]:
        """Exit a community and delete it for the signed-in user ('Exit and delete for me').

        The community with its groups, admins and member list is removed
        permanently. This cannot be undone. Use exit_community to leave without
        deleting.
        """
        await client.delete(f"/v1/communities/{seg(community_id, 'Community')}", mode="delete")
        return {"community_id": community_id, "deleted": True}

    @mcp.tool(annotations=rw("Open Chat with Community Member", destructive=False))
    async def open_chat_with_community_member(
        community_id: str, member_id: str
    ) -> dict[str, Any]:
        """Open the 1:1 chat with a member of a community, creating it if needed ('Message <name>').

        `member_id` is a member id from get_community. Returns the chat id to
        use with send_text_message. Calling again returns the same chat. You
        cannot open a chat with yourself here.
        """
        result = await client.post(
            f"/v1/communities/{seg(community_id, 'Community')}/members/{seg(member_id, 'Community member')}/chat"
        )
        return {"community_id": community_id, "member_id": member_id, "chat_id": result.get("chat_id")}
