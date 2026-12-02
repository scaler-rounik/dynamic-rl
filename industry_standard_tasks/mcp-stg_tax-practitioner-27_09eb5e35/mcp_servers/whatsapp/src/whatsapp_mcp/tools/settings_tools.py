"""Settings: Privacy, Notifications and Chats (all stored on the signed-in user's preferences)."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.tools._helpers import require_ids, ro, rw

Audience = Literal["everyone", "contacts", "contacts_except", "nobody"]
GroupsAudience = Literal["everyone", "contacts", "contacts_except"]

_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


def _audience_patch(
    body: dict[str, Any],
    field: str,
    mode: Optional[str],
    excluded: Optional[list[str]],
    current: dict[str, Any],
) -> None:
    """Mirror the privacy pickers: a non-'except' mode clears the exclusion list,
    'contacts_except' saves the picked contacts with it."""
    key = f"{field}_excluded"
    arg = f"{field}_excluded_contact_ids"
    if mode is None:
        if excluded is not None:
            if current.get(field) != "contacts_except":
                raise ToolError(
                    f"'{arg}' only applies when '{field}' is 'contacts_except'; pass "
                    f"{field}='contacts_except' as well."
                )
            body[key] = require_ids(excluded, arg, allow_empty=True)
        return
    body[field] = mode
    if mode == "contacts_except":
        body[key] = (
            require_ids(excluded, arg, allow_empty=True)
            if excluded is not None
            else list(current.get(key) or [])
        )
    else:
        if excluded:
            raise ToolError(f"'{arg}' can only be given with {field}='contacts_except'.")
        body[key] = []


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("Get Privacy Settings"))
    async def get_privacy_settings() -> dict[str, Any]:
        """Read the signed-in user's Settings > Privacy values.

        Covers last_seen, online, profile_photo, about and groups audiences
        (with their excluded-contact lists), read_receipts,
        default_message_timer, app_lock_enabled, block_unknown_messages and
        disable_link_previews. Status privacy and blocked contacts have their
        own tools (get_status_privacy, list_blocked_contacts).
        """
        return await client.get("/v1/privacy-settings")

    @mcp.tool(annotations=rw("Update Privacy Settings", destructive=True))
    async def update_privacy_settings(
        last_seen: Optional[Audience] = None,
        last_seen_excluded_contact_ids: Optional[list[str]] = None,
        profile_photo: Optional[Audience] = None,
        profile_photo_excluded_contact_ids: Optional[list[str]] = None,
        about: Optional[Audience] = None,
        about_excluded_contact_ids: Optional[list[str]] = None,
        groups: Optional[GroupsAudience] = None,
        groups_excluded_contact_ids: Optional[list[str]] = None,
        online: Optional[Literal["everyone", "same_as_last_seen"]] = None,
        read_receipts: Optional[bool] = None,
        default_message_timer: Optional[Literal["off", "24h", "7d", "90d"]] = None,
        block_unknown_messages: Optional[bool] = None,
        disable_link_previews: Optional[bool] = None,
        app_lock_enabled: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Change the signed-in user's own Settings > Privacy values. Only the arguments you pass change.

        `last_seen`, `profile_photo`, `about`: who can see your last seen /
        profile photo / About — 'everyone', 'contacts', 'contacts_except' or
        'nobody'. `groups`: who can add you to groups — 'everyone', 'contacts'
        or 'contacts_except' ('nobody' is not offered). With 'contacts_except'
        pass the matching `..._excluded_contact_ids` (ids of saved contacts
        from list_contacts to exclude; unknown ids are rejected); choosing any
        other value clears that exclusion list. `online`:
        'everyone' or 'same_as_last_seen'. `read_receipts`: send and receive
        read receipts. `default_message_timer`: disappearing-messages timer
        for new chats — 'off', '24h', '7d' or '90d'. `block_unknown_messages`
        and `disable_link_previews` are the Advanced switches.
        `app_lock_enabled` is the App lock switch.
        """
        current = await client.get("/v1/privacy-settings")
        body: dict[str, Any] = {}
        _audience_patch(body, "last_seen", last_seen, last_seen_excluded_contact_ids, current)
        _audience_patch(body, "profile_photo", profile_photo, profile_photo_excluded_contact_ids, current)
        _audience_patch(body, "about", about, about_excluded_contact_ids, current)
        _audience_patch(body, "groups", groups, groups_excluded_contact_ids, current)
        # The app's "My contacts except..." picker only offers saved, unblocked contacts.
        given = {
            "last_seen": last_seen_excluded_contact_ids, "profile_photo": profile_photo_excluded_contact_ids,
            "about": about_excluded_contact_ids, "groups": groups_excluded_contact_ids,
        }
        picked = {cid for ids in given.values() for cid in require_ids(ids, "ids", allow_empty=True)}
        if picked:
            known = {c["id"] for c in await client.get("/v1/contacts", my_contacts_only=True)}
            for field, ids in given.items():
                missing = [cid for cid in require_ids(ids, "ids", allow_empty=True) if cid not in known]
                if missing:
                    raise ToolError(
                        f"'{field}_excluded_contact_ids' has ids that are not saved, unblocked contacts: "
                        f"{', '.join(missing)}. Use list_contacts with my_contacts_only=true for valid ids."
                    )
        for key, value in {
            "online": online,
            "read_receipts": read_receipts,
            "default_message_timer": default_message_timer,
            "block_unknown_messages": block_unknown_messages,
            "disable_link_previews": disable_link_previews,
            "app_lock_enabled": app_lock_enabled,
        }.items():
            if value is not None:
                body[key] = value
        if not body:
            raise ToolError("Pass at least one privacy setting to change.")
        return await client.patch("/v1/privacy-settings", body)

    @mcp.tool(annotations=ro("Get Notification Settings"))
    async def get_notification_settings() -> dict[str, Any]:
        """Read the signed-in user's Settings > Notifications switches.

        Three categories (messages, groups, status) each with `_show`,
        `_reactions` and `_sound`, plus show_previews, outgoing_sounds and
        background_sync.
        """
        return await client.get("/v1/notification-settings")

    @mcp.tool(annotations=rw("Update Notification Settings", destructive=True))
    async def update_notification_settings(
        messages_show: Optional[bool] = None,
        messages_reactions: Optional[bool] = None,
        messages_sound: Optional[bool] = None,
        groups_show: Optional[bool] = None,
        groups_reactions: Optional[bool] = None,
        groups_sound: Optional[bool] = None,
        status_show: Optional[bool] = None,
        status_reactions: Optional[bool] = None,
        status_sound: Optional[bool] = None,
        show_previews: Optional[bool] = None,
        outgoing_sounds: Optional[bool] = None,
        background_sync: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Change the signed-in user's own Settings > Notifications switches. Only the arguments you pass change.

        `messages_show` / `groups_show` / `status_show`: show notifications
        for incoming messages / group messages / status updates. As in the
        app, switching a category's `_show` also switches that category's
        `_reactions` to the same value unless you pass `_reactions` yourself.
        `messages_reactions` / `groups_reactions` / `status_reactions`: show
        reaction notifications. `*_sound`: play a sound. `show_previews`: show
        message text in notifications. `outgoing_sounds`: play a sound when
        sending. `background_sync`: background sync.
        """
        given = {
            "messages_show": messages_show, "messages_reactions": messages_reactions,
            "messages_sound": messages_sound, "groups_show": groups_show,
            "groups_reactions": groups_reactions, "groups_sound": groups_sound,
            "status_show": status_show, "status_reactions": status_reactions,
            "status_sound": status_sound, "show_previews": show_previews,
            "outgoing_sounds": outgoing_sounds, "background_sync": background_sync,
        }
        body = {k: v for k, v in given.items() if v is not None}
        for category in ("messages", "groups", "status"):
            show = given[f"{category}_show"]
            if show is not None and given[f"{category}_reactions"] is None:
                body[f"{category}_reactions"] = show
        if not body:
            raise ToolError("Pass at least one notification switch to change.")
        return await client.patch("/v1/notification-settings", body)

    @mcp.tool(annotations=ro("Get Chat Settings"))
    async def get_chat_settings() -> dict[str, Any]:
        """Read the signed-in user's Settings > Chats values.

        theme, wallpaper + wallpaper_doodles, media_upload_quality, the four
        media auto-download switches, spell_check, replace_text_with_emoji and
        enter_to_send.
        """
        return await client.get("/v1/chat-settings")

    @mcp.tool(annotations=rw("Update Chat Settings", destructive=True))
    async def update_chat_settings(
        theme: Optional[Literal["dark", "system"]] = None,
        wallpaper: Optional[str] = None,
        wallpaper_doodles: Optional[bool] = None,
        media_upload_quality: Optional[Literal["standard", "hd"]] = None,
        media_autodownload_photos: Optional[bool] = None,
        media_autodownload_audio: Optional[bool] = None,
        media_autodownload_videos: Optional[bool] = None,
        media_autodownload_documents: Optional[bool] = None,
        spell_check: Optional[bool] = None,
        replace_text_with_emoji: Optional[bool] = None,
        enter_to_send: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Change the signed-in user's own Settings > Chats values. Only the arguments you pass change.

        `theme`: 'dark' or 'system' (light mode is not available in this app).
        `wallpaper`: a hex colour such as '#0F2424', or '' to restore the
        default. `wallpaper_doodles`: the Doodles overlay.
        `media_upload_quality`: 'standard' or 'hd'. `media_autodownload_photos`
        / `_audio` / `_videos` / `_documents`: download that kind of incoming
        media automatically. `spell_check`, `replace_text_with_emoji` and
        `enter_to_send` are the composer switches.
        """
        body = {
            k: v
            for k, v in {
                "theme": theme,
                "wallpaper_doodles": wallpaper_doodles,
                "media_upload_quality": media_upload_quality,
                "media_autodownload_photos": media_autodownload_photos,
                "media_autodownload_audio": media_autodownload_audio,
                "media_autodownload_videos": media_autodownload_videos,
                "media_autodownload_documents": media_autodownload_documents,
                "spell_check": spell_check,
                "replace_text_with_emoji": replace_text_with_emoji,
                "enter_to_send": enter_to_send,
            }.items()
            if v is not None
        }
        if wallpaper is not None:
            colour = wallpaper.strip()
            if colour and not _HEX.fullmatch(colour):
                raise ToolError(
                    f"'wallpaper' must be a hex colour like '#0F2424', or '' for the default "
                    f"(got '{wallpaper}')."
                )
            body["wallpaper"] = colour
        if not body:
            raise ToolError("Pass at least one chat setting to change.")
        return await client.patch("/v1/chat-settings", body)
