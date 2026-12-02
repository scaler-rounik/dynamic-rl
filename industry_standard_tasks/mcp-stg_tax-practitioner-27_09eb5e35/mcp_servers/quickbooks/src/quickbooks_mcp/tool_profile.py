"""Tool profiles: serve a named subset of the registered tools.

``MCP_TOOL_PROFILE`` picks the profile:

* unset, empty or ``full``  every registered tool (nothing here changes anything);
* ``tasks``                 only the tools named in ``profiles/tasks.json``; a call to any
                            other registered tool is refused, saying it is not in the profile;
* anything else             the server refuses to start.

A profile only filters. It is applied once, in ``server.build_server``, after every
tool is registered: the tools it leaves out are removed from the registry (so
``tools/list`` no longer shows them and nothing can run them) and their names are
kept so that a call gets a clear refusal instead of "unknown tool". No tool's name,
description, schema or behaviour depends on the profile.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources

from mcp.server.fastmcp import FastMCP

from quickbooks_mcp import config

FULL = "full"
# Named profiles; each has a list at profiles/<name>.json inside this package.
PROFILES = ("tasks",)
VALID_VALUES = (FULL, *PROFILES)


class ToolProfileError(RuntimeError):
    """The requested profile cannot be served; the server must not start."""


@dataclass(frozen=True)
class ActiveProfile:
    """The profile a server was built with, and the registered tools it leaves out."""

    name: str = FULL
    withheld: frozenset[str] = frozenset()

    def refusal(self, tool: str) -> str | None:
        """Why ``tool`` cannot be called under this profile, or None when the profile does not withhold it."""
        if tool not in self.withheld:
            return None
        return (
            f"Tool '{tool}' is not part of the active tool profile '{self.name}' "
            f"(MCP_TOOL_PROFILE={self.name}) and cannot be called on this server. "
            "Nothing was done. tools/list shows the tools this profile provides."
        )


def load(name: str) -> list[str]:
    """The tool names of profile ``name``, from ``profiles/<name>.json``, in the order given there."""
    source = resources.files(__package__).joinpath("profiles", f"{name}.json")
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ToolProfileError(f"Tool profile '{name}': the list profiles/{name}.json is missing from the package.") from None
    except ValueError as exc:
        raise ToolProfileError(f"Tool profile '{name}': profiles/{name}.json is not valid JSON ({exc}).") from None
    tools = data.get("tools") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("profile") != name:
        raise ToolProfileError(f"Tool profile '{name}': profiles/{name}.json must be an object with \"profile\": \"{name}\".")
    if not isinstance(tools, list) or not tools or not all(isinstance(item, str) and item for item in tools):
        raise ToolProfileError(f"Tool profile '{name}': \"tools\" in profiles/{name}.json must be a non-empty list of tool names.")
    repeated = sorted({item for item in tools if tools.count(item) > 1})
    if repeated:
        raise ToolProfileError(f"Tool profile '{name}': profiles/{name}.json names a tool more than once: {', '.join(repeated)}.")
    return tools


def apply(mcp: FastMCP) -> ActiveProfile:
    """Restrict ``mcp`` to the profile named by ``MCP_TOOL_PROFILE``. Call once, after every tool is registered."""
    name = config.tool_profile()
    if name == FULL:
        return ActiveProfile()
    if name not in PROFILES:
        raise ToolProfileError(
            f"MCP_TOOL_PROFILE={name!r} is not a tool profile. Valid values: "
            f"{', '.join(VALID_VALUES)} (unset or empty means {FULL}: every tool)."
        )
    allowed = load(name)
    registered = [tool.name for tool in mcp._tool_manager.list_tools()]
    unknown = sorted(set(allowed) - set(registered))
    if unknown:
        # The list and the code have drifted apart: serving a shorter list than the file says would go unnoticed.
        raise ToolProfileError(
            f"Tool profile '{name}': profiles/{name}.json names tools this server does not register: {', '.join(unknown)}."
        )
    keep = set(allowed)
    withheld = [tool for tool in registered if tool not in keep]
    for tool in withheld:
        mcp.remove_tool(tool)
    return ActiveProfile(name=name, withheld=frozenset(withheld))
