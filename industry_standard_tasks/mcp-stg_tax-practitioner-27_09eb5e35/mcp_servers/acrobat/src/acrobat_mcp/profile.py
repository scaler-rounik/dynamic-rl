"""Tool profiles: an optional, named subset of the server's tools.

``MCP_TOOL_PROFILE`` decides what ``tools/list`` offers:

* unset, empty or ``full`` - every tool. Nothing in this module changes the server;
* ``tasks``                - only the tools named in ``profiles/tasks.json``. A call to any
  other tool is refused with an error saying it is not part of the active profile;
* any other value          - the server refuses to start and names the valid values.

Why it exists: the eight app servers of the suite are declared together, and one model
API accepts at most 512 function declarations in a request. With the ``tasks`` profile
every server offers its reading tools plus the few writing tools that are the app's
primary user actions, and every model gets that same list.

The list is data, kept beside the code so it can be reviewed without reading code. It is
applied in exactly one place, :func:`apply_tool_profile`, which ``server.build_server``
calls once every tool is registered. No tool's name, description, schema or behaviour is
touched: a profile only decides which of them are offered.

One thing follows the profile besides the list: what an error message suggests. A message
that would send the caller to a tool left out of the profile asks :func:`is_offered` first
and says what the app does instead of naming a tool that is not there.
"""

from __future__ import annotations

import json
import logging
from importlib import resources
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP

from acrobat_mcp.config import get_tool_profile

logger = logging.getLogger(__name__)

ENV_VAR = "MCP_TOOL_PROFILE"
FULL = "full"
# Profile name -> its list, a JSON file in the ``profiles`` folder of this package.
PROFILE_FILES: dict[str, str] = {"tasks": "tasks.json"}
VALID_VALUES: tuple[str, ...] = (FULL, *PROFILE_FILES)

# The tools the active profile leaves out (empty for ``full``); set by apply_tool_profile.
_left_out: frozenset[str] = frozenset()


def is_offered(tool_name: str) -> bool:
    """Whether the server offers ``tool_name`` under the active profile.

    For error messages: they name another tool only when the caller can really call it.
    """
    return tool_name not in _left_out


class ToolProfileError(Exception):
    """The requested profile cannot be served. The server must not start."""


def requested_profile() -> str:
    """The profile ``MCP_TOOL_PROFILE`` asks for: ``full`` (also unset / empty) or a named one."""
    value = get_tool_profile()
    if value in ("", FULL):
        return FULL
    if value not in PROFILE_FILES:
        raise ToolProfileError(
            f"{ENV_VAR}={value!r} is not a tool profile of this server. "
            f"Valid values: {', '.join(VALID_VALUES)} (unset or empty means {FULL})."
        )
    return value


def load_profile(name: str) -> dict[str, Any]:
    """Read and shape-check ``profiles/<name>.json``.

    Shape: ``{"profile": name, "tools": [names], "kept_writing_tools": {name: reason}, "rule": text}``.
    """
    file_name = PROFILE_FILES[name]
    where = f"profiles/{file_name}"
    try:
        # The one file this server reads: its own tool list, shipped inside the package.
        text = resources.files("acrobat_mcp").joinpath("profiles", file_name).read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, ValueError) as exc:
        raise ToolProfileError(f"The '{name}' tool profile could not be read from {where}: {exc}") from exc
    if not isinstance(data, dict) or data.get("profile") != name:
        raise ToolProfileError(f"{where} must be a JSON object whose \"profile\" is \"{name}\".")
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools or not all(isinstance(t, str) and t for t in tools):
        raise ToolProfileError(f"{where}: \"tools\" must be a non-empty list of tool names.")
    duplicates = sorted({t for t in tools if tools.count(t) > 1})
    if duplicates:
        raise ToolProfileError(f"{where}: \"tools\" names these more than once: {', '.join(duplicates)}.")
    kept = data.get("kept_writing_tools")
    if not isinstance(kept, dict) or not all(isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in kept.items()):
        raise ToolProfileError(f"{where}: \"kept_writing_tools\" must map each kept writing tool to its reason.")
    if not isinstance(data.get("rule"), str) or not data["rule"].strip():
        raise ToolProfileError(f"{where}: \"rule\" must state the rule the list follows.")
    return data


def _refusal(tool_name: str, profile: str) -> mcp_types.ServerResult:
    message = (
        f"Tool '{tool_name}' is not part of the active tool profile '{profile}' "
        f"({ENV_VAR}={profile}), so it was not run and nothing was changed. "
        "Call tools/list to see the tools this server offers."
    )
    return mcp_types.ServerResult(
        mcp_types.CallToolResult(content=[mcp_types.TextContent(type="text", text=message)], isError=True)
    )


def apply_tool_profile(mcp: FastMCP) -> str:
    """Narrow ``mcp`` to the profile ``MCP_TOOL_PROFILE`` names. Returns the active profile.

    Call it once, after every tool is registered and after the call handler is in its final
    form, before the server serves. With ``full`` it returns at once and the server is as it
    was. Otherwise the tools outside the list leave ``tools/list``, and a call to one of them
    is answered with a refusal that names the profile. A list that does not fit the server
    (an unknown name, a reading tool left out, a writing tool kept without a reason) stops
    the start: serving a list other than the reviewed one would be worse than not serving.
    """
    global _left_out
    name = requested_profile()
    if name == FULL:
        _left_out = frozenset()
        return FULL

    profile = load_profile(name)
    where = f"profiles/{PROFILE_FILES[name]}"
    listed = set(profile["tools"])
    kept_writing = set(profile["kept_writing_tools"])
    registered = {tool.name: tool for tool in mcp._tool_manager.list_tools()}  # noqa: SLF001
    reading = {
        tool_name
        for tool_name, tool in registered.items()
        if tool.annotations is not None and tool.annotations.readOnlyHint is True
    }

    problems: list[str] = []
    if listed - set(registered):
        problems.append(f"names tools this server does not have: {', '.join(sorted(listed - set(registered)))}")
    if reading - listed:
        problems.append(f"leaves out read-only tools: {', '.join(sorted(reading - listed))}")
    listed_writing = (listed & set(registered)) - reading
    if listed_writing != kept_writing:
        problems.append(
            "\"kept_writing_tools\" must name exactly the writing tools in \"tools\" "
            f"(in tools: {', '.join(sorted(listed_writing)) or 'none'}; "
            f"explained: {', '.join(sorted(kept_writing)) or 'none'})"
        )
    if problems:
        raise ToolProfileError(f"{where} does not fit this server: " + "; ".join(problems) + ".")

    hidden = frozenset(set(registered) - listed)
    for tool_name in hidden:
        mcp.remove_tool(tool_name)
    _left_out = hidden

    low_level = mcp._mcp_server  # noqa: SLF001
    serve_call = low_level.request_handlers[mcp_types.CallToolRequest]

    async def handler(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        if req.params.name in hidden:
            return _refusal(req.params.name, name)
        return await serve_call(req)

    low_level.request_handlers[mcp_types.CallToolRequest] = handler
    logger.info(
        "Tool profile '%s': offering %d of %d tools (%d read-only, %d writing).",
        name, len(listed), len(registered), len(reading), len(kept_writing),
    )
    return name
