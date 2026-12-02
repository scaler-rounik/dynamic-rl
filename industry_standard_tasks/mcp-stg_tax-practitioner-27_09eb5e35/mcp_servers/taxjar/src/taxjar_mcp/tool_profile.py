"""Tool profiles: an optional, fixed subset of the tools this server offers.

``MCP_TOOL_PROFILE`` selects it:

* unset, empty or ``full`` — every tool; the server is exactly what it is without this module.
* ``tasks`` — only the tools named in ``profiles/tasks.json`` (the list kept beside this file,
  so it ships wherever the source ships). ``tools/list`` returns those, and a call to any
  other tool is refused with an error that says the tool is not part of the active profile.
* anything else — the server refuses to start and names the valid values.

``apply`` is the one place a profile takes effect. ``server.build_server`` calls it once, after
every tool is registered and before anything is served. A profile only decides which tools are
served: it changes no tool's behaviour, name, description or schema, and it gives the server
no access it did not have (the one file read here is the server's own profile list).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP

ENV_VAR = "MCP_TOOL_PROFILE"
FULL = "full"
# Profiles with a list in profiles/<name>.json. The variable is checked against these names
# before any path is built, so its value never reaches the file system.
LISTED_PROFILES = ("tasks",)
VALID_VALUES = (FULL, *LISTED_PROFILES)

_PROFILE_DIR = Path(__file__).resolve().parent / "profiles"


class ToolProfileError(ValueError):
    """The requested profile cannot be served; the server must not start."""


def active_profile() -> str:
    """The profile named by ``MCP_TOOL_PROFILE`` (``full`` when it is unset or empty)."""
    # The name is written out (not ENV_VAR) so that a scan of the source for the environment
    # variables the server reads — the validation does one — finds it.
    value = (os.environ.get("MCP_TOOL_PROFILE") or "").strip()
    if not value:
        return FULL
    if value not in VALID_VALUES:
        raise ToolProfileError(
            f"{ENV_VAR}={value!r} is not a tool profile of this server. Valid values: "
            f"{', '.join(VALID_VALUES)} (unset or empty means {FULL})."
        )
    return value


def profile_path(name: str) -> Path:
    """Where the list of a listed profile lives inside the package."""
    if name not in LISTED_PROFILES:
        raise ToolProfileError(f"'{name}' has no tool list. Listed profiles: {', '.join(LISTED_PROFILES)}.")
    return _PROFILE_DIR / f"{name}.json"


def load_profile(name: str) -> tuple[str, ...]:
    """The tool names of a listed profile, in the order the file gives them."""
    path = profile_path(name)
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolProfileError(f"tool profile '{name}': cannot read {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("profile") != name:
        raise ToolProfileError(f"tool profile '{name}': {path} does not declare \"profile\": \"{name}\".")
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools or not all(isinstance(t, str) and t for t in tools):
        raise ToolProfileError(f"tool profile '{name}': {path} needs a non-empty \"tools\" list of tool names.")
    repeated = sorted({t for t in tools if tools.count(t) > 1})
    if repeated:
        raise ToolProfileError(f"tool profile '{name}': {path} names a tool more than once: {', '.join(repeated)}.")
    return tuple(tools)


def _refuse_calls(mcp: FastMCP, profile: str, withheld: frozenset[str]) -> None:
    """Answer a call to a tool outside the profile with a tool error that says so."""
    low_level = mcp._mcp_server  # noqa: SLF001
    base_handler = low_level.request_handlers[mcp_types.CallToolRequest]

    async def dispatch(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        name = req.params.name
        if name not in withheld:
            return await base_handler(req)
        message = (
            f"Tool '{name}' is not part of the active tool profile '{profile}' "
            f"({ENV_VAR}={profile}), so this server does not offer it and nothing was done. "
            "Call tools/list to see the tools that are available."
        )
        return mcp_types.ServerResult(
            mcp_types.CallToolResult(
                content=[mcp_types.TextContent(type="text", text=message)],
                isError=True,
            )
        )

    low_level.request_handlers[mcp_types.CallToolRequest] = dispatch


def apply(mcp: FastMCP) -> str:
    """Restrict a fully registered server to the active profile; return the profile's name.

    With the ``full`` profile nothing is touched. Otherwise every tool the profile does not
    name is taken out of the server (so ``tools/list`` no longer shows it) and a call to one
    is refused. A list naming a tool the server does not have is a mistake in the list, and
    the server refuses to start rather than serve a profile that is not the one written down.
    """
    profile = active_profile()
    if profile == FULL:
        return profile
    listed = load_profile(profile)
    registered = [tool.name for tool in mcp._tool_manager.list_tools()]  # noqa: SLF001
    unknown = sorted(set(listed) - set(registered))
    if unknown:
        raise ToolProfileError(
            f"tool profile '{profile}': {profile_path(profile)} names tools this server does "
            f"not have: {', '.join(unknown)}."
        )
    withheld = frozenset(registered) - frozenset(listed)
    for name in registered:
        if name in withheld:
            mcp.remove_tool(name)
    _refuse_calls(mcp, profile, withheld)
    print(
        f"taxjar-mcp: tool profile '{profile}' active — serving {len(listed)} of "
        f"{len(registered)} tools ({ENV_VAR}={profile})",
        file=sys.stderr,
        flush=True,
    )
    return profile
