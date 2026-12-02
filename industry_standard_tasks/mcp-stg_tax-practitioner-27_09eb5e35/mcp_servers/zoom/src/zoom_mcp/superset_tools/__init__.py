"""Tool registration aggregator for the superset endpoint (every tool is backed by HTTP routes)."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from zoom_mcp.superset_tools.breakout_tools import register_breakout_tools
from zoom_mcp.superset_tools.chat_tools import register_chat_tools
from zoom_mcp.superset_tools.in_meeting_tools import register_in_meeting_tools
from zoom_mcp.superset_tools.lookup_tools import register_lookup_tools
from zoom_mcp.superset_tools.meeting_survey_tools import register_meeting_survey_tools
from zoom_mcp.superset_tools.profile_tools import register_profile_tools
from zoom_mcp.superset_tools.recording_mgmt_tools import register_recording_mgmt_tools
from zoom_mcp.superset_tools.scheduling_tools import register_scheduling_tools
from zoom_mcp.superset_tools.summary_tools import register_summary_tools
from zoom_mcp.superset_tools.survey_tools import register_survey_tools


def register_superset_tools(mcp: FastMCP) -> None:
    """Register every tool of the superset endpoint except the Zoom-catalog ones."""
    register_lookup_tools(mcp)            # status, meetings, templates, directory, option lists
    register_scheduling_tools(mcp)        # schedule / edit / trash / template
    register_in_meeting_tools(mcp)        # instant, join/leave/end, self + host controls, reactions
    register_chat_tools(mcp)              # chat + host tools switches
    register_breakout_tools(mcp)          # breakout sessions, rooms, assignments
    register_survey_tools(mcp)            # survey / poll / quiz library
    register_meeting_survey_tools(mcp)    # polls in a meeting, survey attached to a meeting
    register_recording_mgmt_tools(mcp)    # recordings + transcripts
    register_summary_tools(mcp)           # meeting summaries
    register_profile_tools(mcp)           # profile + preferences
