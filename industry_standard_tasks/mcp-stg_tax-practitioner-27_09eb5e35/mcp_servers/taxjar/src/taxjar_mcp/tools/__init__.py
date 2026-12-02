"""Tool registration aggregator: one ``register(mcp)`` per area module."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from taxjar_mcp.tools import (
    filing_tools,
    nexus_tools,
    profile_tools,
    report_tools,
    state_settings_tools,
    status_tools,
    team_tools,
    transaction_tools,
)


def register_all_tools(mcp: FastMCP) -> None:
    """Register every tool, grouped the way the app's screens are."""
    status_tools.register(mcp)          # backend health, the app's "today", the current user
    profile_tools.register(mcp)         # business profile, addresses, notification prefs
    team_tools.register(mcp)            # users & roles
    nexus_tools.register(mcp)           # nexus states: list / add / remove / reinstate
    state_settings_tools.register(mcp)  # per-state registration + calculation settings
    filing_tools.register(mcp)          # filing history
    transaction_tools.register(mcp)     # spreadsheet imports, transactions, exemptions
    report_tools.register(mcp)          # dashboard and reports (read-only)
