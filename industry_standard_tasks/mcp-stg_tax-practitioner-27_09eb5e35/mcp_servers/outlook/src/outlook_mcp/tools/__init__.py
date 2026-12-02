"""Tool registration: one ``register(mcp)`` per area module."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from outlook_mcp.tools import (
    attachment_tools,
    category_tools,
    compose_tools,
    folder_tools,
    message_tools,
    read_tools,
    rule_tools,
    settings_tools,
    signature_tools,
)


def register_all_tools(mcp: FastMCP) -> None:
    """Register every Outlook tool on the given server."""
    read_tools.register(mcp)        # connection, profile, folder pane, message list, search, reading pane
    attachment_tools.register(mcp)  # read an attachment's text / bytes / image
    compose_tools.register(mcp)     # send, reply, forward, drafts
    message_tools.register(mcp)     # read state, flag, pin, categories, snooze, move / delete, junk, ignore
    folder_tools.register(mcp)      # folders
    category_tools.register(mcp)    # categories
    signature_tools.register(mcp)   # signatures and their defaults
    rule_tools.register(mcp)        # inbox rules
    settings_tools.register(mcp)    # settings pages, recent searches
