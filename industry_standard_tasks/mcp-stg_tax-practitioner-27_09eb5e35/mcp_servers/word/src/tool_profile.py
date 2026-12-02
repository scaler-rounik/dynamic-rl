"""Tool profiles: serve a fixed, named subset of the server's tools.

``MCP_TOOL_PROFILE`` selects what the server offers:

* unset, empty or ``full`` - every tool; nothing is added to the server, it behaves exactly
  as it does without this module;
* ``tasks`` - only the tools named in ``profiles/tasks.json``: ``tools/list`` returns those
  and no others, and a call to any other tool is refused with a tool error that says the tool
  is not part of the active profile (and, for a tool the file's ``left_out`` names, which
  listed tool does the same);
* any other value - the server does not start, and says which values are valid.

The profile is applied in one place: :func:`apply_tool_profile`, which ``server.py`` calls once
after every tool is registered and before the server serves.  It puts one middleware in front
of ``tools/list`` and ``tools/call``.  No tool's name, description, schema or behaviour is
touched, so a tool that is in the profile is served exactly as the full server serves it.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Iterable

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext

logger = logging.getLogger(__name__)

ENV_VAR = "MCP_TOOL_PROFILE"
FULL_PROFILE = "full"
# Profiles with a list in profiles/<name>.json.  "full" needs none: it is every registered tool.
PROFILE_NAMES: tuple[str, ...] = ("tasks",)
PROFILES_DIR = Path(__file__).resolve().parent / "profiles"


def _refuse_to_start(message: str) -> SystemExit:
    """The error that stops the server: one line on stderr, exit status 1."""
    return SystemExit(f"{ENV_VAR}: {message}")


def load_profile(name: str) -> tuple[str, ...]:
    """The tool names of profile *name*, read from ``profiles/<name>.json``."""
    return _read_profile(name)[0]


def _read_profile(name: str) -> tuple[tuple[str, ...], dict[str, str]]:
    """``(tool names, left_out)`` of profile *name*: ``left_out`` maps a tool the profile leaves out
    to the served tool that does the same (optional in the file)."""
    path = PROFILES_DIR / f"{name}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise _refuse_to_start(f"cannot read the list of profile '{name}' at {path}: {exc}") from None
    tools = data.get("tools") if isinstance(data, dict) else None
    well_formed = (
        isinstance(data, dict)
        and data.get("profile") == name
        and isinstance(tools, list)
        and bool(tools)
        and all(isinstance(tool, str) and tool for tool in tools)
        and len(set(tools)) == len(tools)
    )
    left_out = data.get("left_out", {}) if isinstance(data, dict) else {}
    if well_formed and not (
        isinstance(left_out, dict)
        and all(isinstance(k, str) and isinstance(v, str) and v in tools and k not in tools for k, v in left_out.items())
    ):
        well_formed = False
    if not well_formed:
        raise _refuse_to_start(
            f"{path} is not a valid profile list: it must be a JSON object with "
            f'"profile": "{name}", "tools": a non-empty list of distinct tool names and, optionally, '
            '"left_out": {tool not in the list: the listed tool that does the same}'
        )
    return tuple(tools), dict(left_out)


class ToolProfileMiddleware(Middleware):
    """Limit ``tools/list`` and ``tools/call`` to the tools of one profile."""

    def __init__(self, profile: str, tool_names: Iterable[str], left_out: dict[str, str] | None = None) -> None:
        self.profile = profile
        self.tool_names = frozenset(tool_names)
        self.left_out = dict(left_out or {})

    async def on_list_tools(self, context: MiddlewareContext, call_next: Any) -> Any:
        tools = await call_next(context)
        return [tool for tool in tools if tool.name in self.tool_names]

    async def on_call_tool(self, context: MiddlewareContext, call_next: Any) -> Any:
        name = getattr(context.message, "name", None)
        if name not in self.tool_names:
            instead = self.left_out.get(str(name))
            raise ToolError(
                f"Tool '{name}' is not part of the active tool profile '{self.profile}' "
                f"({ENV_VAR}={self.profile}) and cannot be called on this server. "
                + (f"{instead} does the same. " if instead else "")
                + "tools/list returns the tools that can be called."
            )
        return await call_next(context)


def apply_tool_profile(mcp: FastMCP, registered_tools: Iterable[str], value: str | None) -> str:
    """Apply the profile selected by *value* (the ``MCP_TOOL_PROFILE`` setting) to *mcp*.

    *registered_tools* are the names of every tool registered on *mcp*.  Returns the name of
    the active profile.  With ``full`` (also unset or empty) *mcp* is left as it is.  Raises
    ``SystemExit`` - the server does not start - for an unknown profile name, an unreadable or
    malformed profile list, and a list that names a tool the server does not have.
    """
    profile = (value or "").strip() or FULL_PROFILE
    if profile == FULL_PROFILE:
        return FULL_PROFILE
    if profile not in PROFILE_NAMES:
        valid = ", ".join(f"'{name}'" for name in (FULL_PROFILE, *PROFILE_NAMES))
        raise _refuse_to_start(
            f"'{profile}' is not a tool profile. Valid values: {valid} "
            f"(unset or empty means '{FULL_PROFILE}')."
        )
    tools, left_out = _read_profile(profile)
    unknown = sorted((set(tools) | set(left_out)) - set(registered_tools))
    if unknown:
        raise _refuse_to_start(
            f"the list of profile '{profile}' ({PROFILES_DIR / (profile + '.json')}) names "
            f"tools this server does not have: {', '.join(unknown)}"
        )
    mcp.add_middleware(ToolProfileMiddleware(profile, tools, left_out))
    logger.info("Tool profile '%s': serving %d of the server's tools", profile, len(tools))
    return profile
