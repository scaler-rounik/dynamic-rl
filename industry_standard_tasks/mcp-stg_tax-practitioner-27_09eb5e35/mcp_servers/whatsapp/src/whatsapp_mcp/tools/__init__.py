"""Tool registration aggregator — one ``register(mcp)`` per feature area."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from whatsapp_mcp.tools import (
    broadcast_tools,
    catalogue_tools,
    channel_tools,
    chat_tools,
    community_tools,
    contact_tools,
    group_tools,
    label_tools,
    media_tools,
    message_tools,
    poll_event_tools,
    profile_tools,
    quick_reply_tools,
    settings_tools,
    status_tools,
)

MODULES = (
    chat_tools,          # chat list management
    message_tools,       # conversation messages
    media_tools,         # message attachments (read / download)
    poll_event_tools,    # polls and events
    contact_tools,       # contacts, starting chats, blocking
    group_tools,         # group chats
    channel_tools,       # channels
    community_tools,     # communities
    label_tools,         # labels
    broadcast_tools,     # broadcast audiences and campaigns
    catalogue_tools,     # catalogue products and collections
    quick_reply_tools,   # quick replies
    status_tools,        # status updates
    settings_tools,      # privacy / notification / chat settings
    profile_tools,       # account and business profile
)


def register_all_tools(mcp: FastMCP) -> None:
    """Register every tool module on ``mcp``."""
    for module in MODULES:
        module.register(mcp)
