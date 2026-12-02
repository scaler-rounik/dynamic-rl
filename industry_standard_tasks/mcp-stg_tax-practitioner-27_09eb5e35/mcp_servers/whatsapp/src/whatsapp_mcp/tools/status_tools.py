"""Status updates (stories): feed, publish, privacy, mute authors, reply, view, delete."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import compact, require_ids, require_text, ro, rw

_HEX_COLOUR = re.compile(r"#[0-9A-F]{6}")

# The text-status composer's 21 background colours (it has three fonts: default, serif, handwriting).
BACKGROUNDS = (
    "#243640", "#26C4DC", "#54C265", "#5696FF", "#57C9FF", "#6E257E", "#74676A",
    "#792138", "#7ACBA5", "#7E90A3", "#8294CA", "#8B6990", "#90A841", "#A62C71",
    "#AE8774", "#B6B327", "#C1A03F", "#C69FCC", "#F0B330", "#FF7B6B", "#FF8A8C",
)


def _status(s: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            k: s.get(k)
            for k in (
                "id", "type", "text_content", "caption", "media_url", "background_color",
                "font", "created_at", "expires_at", "is_viewed",
            )
        }
    )


def _author(a: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            "user_id": a.get("user_id"),
            "jid": a.get("jid"),
            "name": a.get("name"),
            "is_muted": a.get("is_muted"),
            "unviewed_count": a.get("unviewed_count"),
            "statuses": [_status(s) for s in a.get("statuses", [])],
        }
    )


async def _feed() -> dict[str, Any]:
    return await client.get("/v1/status/feed")


def _locate(feed: dict[str, Any], status_id: str) -> Optional[tuple[Optional[str], dict[str, Any]]]:
    """(author user id, status) for an active status id; author is None for my own."""
    mine = feed.get("my_status") or {}
    for s in mine.get("statuses", []):
        if s.get("id") == status_id:
            return None, s
    for bucket in ("recent", "viewed", "hidden"):
        for author in feed.get(bucket, []):
            for s in author.get("statuses", []):
                if s.get("id") == status_id:
                    return author.get("user_id"), s
    return None


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("Get Status Feed"))
    async def get_status_feed() -> dict[str, Any]:
        """Read the Status tab: the signed-in user's own active statuses and other people's.

        `my_status` holds your own updates (ids usable with delete_status).
        `recent`, `viewed` and `hidden` list authors with their `user_id` and
        active statuses: `recent` has unviewed updates, `viewed` only viewed
        ones, `hidden` are authors you muted. Statuses expire 24 hours after
        posting and then leave the feed.
        """
        feed = await _feed()
        mine = feed.get("my_status") or {}
        return {
            "my_status": compact(
                {
                    "user_id": mine.get("user_id"),
                    "has_status": mine.get("has_status"),
                    "statuses": [_status(s) for s in mine.get("statuses", [])],
                }
            ),
            "recent": [_author(a) for a in feed.get("recent", [])],
            "viewed": [_author(a) for a in feed.get("viewed", [])],
            "hidden": [_author(a) for a in feed.get("hidden", [])],
        }

    @mcp.tool(annotations=rw("Publish Text Status", destructive=False))
    async def publish_text_status(
        text: str,
        background_color: Optional[str] = None,
        font: Literal["default", "serif", "handwriting", "sans_serif"] = "default",
    ) -> dict[str, Any]:
        """Publish a text status update as the signed-in user. It expires after 24 hours.

        `text` is required. `background_color` is a '#RRGGBB' hex colour; the
        app's composer offers #243640, #26C4DC, #54C265, #5696FF, #57C9FF,
        #6E257E, #74676A, #792138, #7ACBA5, #7E90A3, #8294CA, #8B6990,
        #90A841, #A62C71, #AE8774, #B6B327, #C1A03F, #C69FCC, #F0B330,
        #FF7B6B and #FF8A8C, and the first of these is used when omitted.
        `font` is 'default' (the sans-serif font; 'sans_serif' is accepted as
        another name for it), 'serif' or 'handwriting'. The status is shared
        with the audience currently set by update_status_privacy. A status can
        only be posted as yourself.
        """
        if not (text or "").strip():
            raise ToolError("'text' must not be empty.")
        colour = (background_color or BACKGROUNDS[0]).strip().upper()
        if not _HEX_COLOUR.fullmatch(colour):
            raise ToolError(
                f"'background_color' must be a hex colour like '#54C265' (got '{background_color}')."
            )
        created = await client.post(
            "/v1/status",
            {
                "type": "text",
                "text_content": text,
                "background_color": colour,
                "font": "default" if font == "sans_serif" else font,
            },
        )
        return _status(created)

    @mcp.tool(annotations=ro("Get Status Privacy"))
    async def get_status_privacy() -> dict[str, Any]:
        """Read who can see the signed-in user's status updates: the mode and the two contact lists."""
        return await client.get("/v1/status/privacy")

    @mcp.tool(annotations=rw("Update Status Privacy", destructive=True))
    async def update_status_privacy(
        mode: Literal["my_contacts", "my_contacts_except", "only_share_with"],
        contact_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Set who can see the signed-in user's own status updates.

        `mode`: 'my_contacts' (all contacts), 'my_contacts_except' (all but
        the contacts in `contact_ids`) or 'only_share_with' (only the contacts
        in `contact_ids`). `contact_ids` are ids from list_contacts and are
        used only by the two list modes, where they replace that mode's list;
        omit them to keep the list already saved for that mode. The other
        mode's saved list is kept, as in the app.
        """
        current = await client.get("/v1/status/privacy")
        excluded = list(current.get("excluded_contact_ids") or [])
        included = list(current.get("included_contact_ids") or [])
        if mode == "my_contacts":
            if contact_ids:
                raise ToolError("'contact_ids' is not used with mode 'my_contacts'.")
        else:
            if contact_ids is not None:
                ids = require_ids(contact_ids, "contact_ids", allow_empty=True)
                known = {c["id"] for c in await client.get("/v1/contacts", my_contacts_only=True)}
                missing = [cid for cid in ids if cid not in known]
                if missing:
                    raise ToolError(
                        f"'contact_ids' has ids that are not saved, unblocked contacts: "
                        f"{', '.join(missing)}. Use list_contacts with my_contacts_only=true for valid ids."
                    )
                if mode == "my_contacts_except":
                    excluded = ids
                else:
                    included = ids
        return await client.put(
            "/v1/status/privacy",
            {"mode": mode, "excluded_contact_ids": excluded, "included_contact_ids": included},
        )

    @mcp.tool(annotations=rw("Mute or Unmute Status Author", destructive=True))
    async def set_status_author_muted(user_id: str, muted: bool) -> dict[str, Any]:
        """Hide (`muted=true`) or unhide (`muted=false`) a contact's status updates.

        `user_id` is the status author's user id from get_status_feed. Muted
        authors move to the feed's `hidden` section. The author must be one of
        your contacts.
        """
        await client.post("/v1/status/mute", {"user_id": user_id, "muted": muted})
        return {"user_id": user_id, "muted": muted}

    @mcp.tool(annotations=rw("Reply to Status", destructive=False))
    async def reply_to_status(status_id: str, text: str) -> dict[str, Any]:
        """Reply to someone's status update with a text message in your 1:1 chat with them.

        `status_id` is an active status from get_status_feed (not your own).
        The chat with the author is found or created, and the reply is sent
        there quoting the status. `text` must be 1-8000 characters. Returns the
        chat id the reply went to.
        """
        body_text = require_text(text, "text", max_length=8000)
        located = _locate(await _feed(), status_id)
        if located is None:
            raise ToolError(
                f"Status '{status_id}' is not an active status. Use get_status_feed for current ids."
            )
        author_id, _ = located
        if author_id is None:
            raise ToolError("You cannot reply to your own status.")
        result = await client.post(
            "/v1/status/reply", {"user_id": author_id, "text": body_text, "status_id": status_id}
        )
        return {"status_id": status_id, "author_user_id": author_id, "chat_id": result.get("chat_id")}

    @mcp.tool(annotations=rw("Mark Status Viewed", destructive=False))
    async def mark_status_viewed(status_id: str) -> dict[str, Any]:
        """Record that the signed-in user has viewed a status update (as opening it does).

        Works for other people's statuses and your own. Viewing twice is harmless.
        """
        await client.post(f"/v1/status/{seg(status_id, 'Status')}/view")
        return {"status_id": status_id, "viewed": True}

    @mcp.tool(annotations=ro("List Status Viewers"))
    async def list_status_viewers(status_id: str) -> dict[str, Any]:
        """List who has viewed one of the signed-in user's own statuses (not available for others' statuses)."""
        result = await client.get(f"/v1/status/{seg(status_id, 'Status')}/views")
        return {
            "status_id": status_id,
            "count": result.get("count", 0),
            "viewers": [
                {k: v.get(k) for k in ("user_id", "name", "viewed_at")}
                for v in result.get("viewers", [])
            ],
        }

    @mcp.tool(annotations=rw("Delete Status", destructive=True))
    async def delete_status(status_id: str) -> dict[str, Any]:
        """Delete one of the signed-in user's own status updates (with its view records).

        Only your own statuses can be deleted; another person's status is
        rejected ('Not your status'). This cannot be undone.
        """
        await client.delete(f"/v1/status/{seg(status_id, 'Status')}")
        return {"deleted": True, "status_id": status_id}
