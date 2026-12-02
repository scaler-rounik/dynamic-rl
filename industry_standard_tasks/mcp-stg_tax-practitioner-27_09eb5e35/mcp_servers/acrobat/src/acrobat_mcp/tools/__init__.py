"""Tool registration aggregator.

One module per area of the app; each exposes ``register(mcp)``.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from acrobat_mcp.tools import (
    agreement_tools,
    annotation_tools,
    comment_tools,
    create_tools,
    edit_tools,
    file_tools,
    fill_sign_tools,
    folder_tools,
    recent_tools,
    signing_tools,
)

_MODULES = (
    file_tools,        # files: list / get / upload / rename / move / delete / compress / convert / pages
    folder_tools,      # folders: list / create
    recent_tools,      # recent, starred, shared-by-you, shared-with-me
    create_tools,      # create PDF: blank / web page / clipboard
    annotation_tools,  # highlight, shapes, freehand, text box, form marks
    edit_tools,        # PDF text: read / blocks / edit
    fill_sign_tools,   # Fill & Sign placements + saved signatures
    comment_tools,     # comments, replies, users
    agreement_tools,   # e-sign agreements: drafts, send, pre-fill, cancel, remind
    signing_tools,     # sign as a recipient, agreement templates
)


def register_all_tools(mcp: FastMCP) -> None:
    """Register every Acrobat tool on ``mcp``."""
    for module in _MODULES:
        module.register(mcp)
