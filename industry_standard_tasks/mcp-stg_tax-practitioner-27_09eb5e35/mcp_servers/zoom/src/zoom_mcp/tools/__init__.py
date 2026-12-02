"""Tool registration aggregator — direct DB access mode (7 tools)."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from zoom_mcp.tools.docs_tools import register_docs_tools
from zoom_mcp.tools.meeting_tools import register_meeting_tools
from zoom_mcp.tools.recording_tools import register_recording_tools
from zoom_mcp.tools.search_tools import register_search_tools


def register_all_tools(mcp: FastMCP) -> None:
    """Register all 7 Zoom MCP tools (DB-backed)."""
    register_docs_tools(mcp)        # 2 tools: create_new_file_with_markdown, get_file_content
    register_meeting_tools(mcp)     # 2 tools: get_meeting_assets, search_meetings
    register_recording_tools(mcp)   # 2 tools: get_recording_resource, recordings_list
    register_search_tools(mcp)      # 1 tool:  search_zoom
