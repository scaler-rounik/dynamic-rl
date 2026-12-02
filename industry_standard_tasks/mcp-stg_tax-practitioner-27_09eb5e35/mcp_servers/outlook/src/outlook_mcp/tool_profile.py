"""Tool profiles: serve a named subset of the registered tools.

``MCP_TOOL_PROFILE`` chooses what ``tools/list`` offers:

* unset, empty or ``full`` - every registered tool; the server is left exactly as it was built.
* ``tasks`` - only the tools named in ``profiles/tasks.json`` (kept beside this module, so it
  ships wherever the source ships). A call to a registered tool outside that list is refused
  with an error saying it is not part of the active profile.
* anything else - ``ToolProfileError``: the server does not start.

A profile only decides which tools are offered. It is applied once, in ``server.build_server``,
after every tool is registered; the tools themselves - names, descriptions, schemas, behaviour -
are not touched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP

from outlook_mcp import config

FULL = "full"
PROFILES: tuple[str, ...] = (FULL, "tasks")
PROFILE_DIR = Path(__file__).resolve().parent / "profiles"


class ToolProfileError(RuntimeError):
    """The requested tool profile cannot be served; the server must not start."""


def requested_profile() -> str:
    """The profile the environment asks for, validated: one of ``PROFILES``."""
    name = config.tool_profile_name() or FULL
    if name not in PROFILES:
        raise ToolProfileError(
            f"{config.TOOL_PROFILE_VARIABLE}={name!r} is not a tool profile. "
            f"Valid values: {', '.join(PROFILES)} (unset or empty means {FULL})."
        )
    return name


def profile_tools(name: str) -> list[str]:
    """The tool names a profile file lists, in file order."""
    path = PROFILE_DIR / f"{name}.json"
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolProfileError(f"Tool profile '{name}' could not be read from {path}: {exc}") from exc
    tools = data.get("tools") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or data.get("profile") != name
        or not isinstance(tools, list)
        or not tools
        or not all(isinstance(tool, str) and tool for tool in tools)
        or len(set(tools)) != len(tools)
    ):
        raise ToolProfileError(
            f"Tool profile file {path} is malformed: expected {{\"profile\": \"{name}\", \"tools\": [...]}} "
            "with a non-empty list of distinct tool names."
        )
    return list(tools)


def apply_tool_profile(mcp: FastMCP) -> str:
    """Limit a fully registered server to the active profile; returns the profile's name.

    Must run after every tool is registered (and after the server's own call handler is
    installed) and before the server starts serving. With the ``full`` profile nothing is changed.
    """
    name = requested_profile()
    if name == FULL:
        return name
    wanted = profile_tools(name)
    registered = mcp._tool_manager._tools  # noqa: SLF001 - the registry tools/list is built from
    unknown = sorted(set(wanted) - set(registered))
    if unknown:
        raise ToolProfileError(
            f"Tool profile '{name}' ({PROFILE_DIR / (name + '.json')}) names tool(s) this server does not "
            f"have: {', '.join(unknown)}."
        )
    total = len(registered)
    withheld = frozenset(registered) - frozenset(wanted)
    for tool in withheld:
        del registered[tool]

    low_level = mcp._mcp_server  # noqa: SLF001
    serve = low_level.request_handlers[mcp_types.CallToolRequest]

    async def guarded(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        if req.params.name in withheld:
            message = (
                f"Tool '{req.params.name}' is not part of the active tool profile '{name}' "
                f"({config.TOOL_PROFILE_VARIABLE}={name}), which offers {len(wanted)} of this server's "
                f"{total} tools. It was not run and nothing was changed. Call tools/list to see the tools "
                "that are available."
            )
            return mcp_types.ServerResult(
                mcp_types.CallToolResult(
                    content=[mcp_types.TextContent(type="text", text=message)],
                    isError=True,
                )
            )
        return await serve(req)

    low_level.request_handlers[mcp_types.CallToolRequest] = guarded
    return name
