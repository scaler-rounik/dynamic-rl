"""Tool profiles: an optional, named subset of this server's tools.

``MCP_TOOL_PROFILE`` selects which tools the server lists and accepts calls for:

* unset, empty or ``full`` - every registered tool (the default);
* ``tasks`` - only the tools named in ``profiles/tasks.json``; a call to any other tool of this
  server is refused with an error that says the tool is not part of the active profile;
* any other value - the server refuses to start.

Why: the suite's eight app servers are declared together and some model APIs cap the number of
function declarations per request, so one fixed, smaller list is served to every model. The
rule behind the list is written in the profile file itself (``rule``).

A profile never changes a tool. ``apply_tool_profile`` runs once, after every tool is
registered and before the server serves, and only decides which tools stay registered.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp import config

ENV_VAR: str = "MCP_TOOL_PROFILE"
FULL_PROFILE: str = "full"
# Profiles kept as lists in ``profiles/<name>.json``. "full" needs no list.
LISTED_PROFILES: tuple[str, ...] = ("tasks",)
PROFILE_DIR: Path = Path(__file__).resolve().parent / "profiles"


class ToolProfileError(Exception):
    """``MCP_TOOL_PROFILE`` or the profile list is unusable: the server must not start."""


@dataclass(frozen=True)
class ActiveProfile:
    """The profile a server runs with and the registered tools it withholds."""

    name: str = FULL_PROFILE
    withheld: frozenset[str] = frozenset()

    def refusal(self, tool: str) -> str | None:
        """The error for a call to ``tool``, or ``None`` when the profile serves it."""
        if tool not in self.withheld:
            return None
        return (
            f"Tool '{tool}' is not part of the active tool profile '{self.name}' "
            f"({ENV_VAR}={self.name}) and was not run. Only the tools in tools/list can be called."
        )


def selected_profile() -> str:
    """The profile ``MCP_TOOL_PROFILE`` asks for; unset or empty means ``full``."""
    value: str = config.tool_profile()
    if value in ("", FULL_PROFILE):
        return FULL_PROFILE
    if value in LISTED_PROFILES:
        return value
    valid: str = ", ".join(f"'{name}'" for name in (FULL_PROFILE, *LISTED_PROFILES))
    raise ToolProfileError(
        f"{ENV_VAR}={value!r} is not a tool profile of this server. Valid values: {valid} "
        f"(unset or empty means '{FULL_PROFILE}': every tool)."
    )


def profile_path(name: str) -> Path:
    return PROFILE_DIR / f"{name}.json"


def load_profile(name: str) -> list[str]:
    """Tool names of ``profiles/<name>.json``, in the order written there."""
    path: Path = profile_path(name)
    try:
        data: Any = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ToolProfileError(f"Tool profile '{name}': cannot read {path} ({type(exc).__name__}: {exc}).") from exc
    tools: Any = data.get("tools") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("profile") != name or not isinstance(tools, list) \
            or not tools or not all(isinstance(tool, str) and tool for tool in tools):
        raise ToolProfileError(
            f"Tool profile '{name}': {path} must be {{\"profile\": \"{name}\", \"tools\": [\"name\", ...], ...}} "
            "with at least one tool name."
        )
    repeated: list[str] = sorted({tool for tool in tools if tools.count(tool) > 1})
    if repeated:
        raise ToolProfileError(f"Tool profile '{name}': {path} names these tools more than once: {repeated}.")
    return tools


def apply_tool_profile(mcp: FastMCP) -> ActiveProfile:
    """Leave only the selected profile's tools registered on ``mcp``.

    Call it once, after every tool is registered and before the server serves. With the
    ``full`` profile nothing is touched. Otherwise the list is held against what is registered
    first, and a list that is out of step stops the server rather than serving a wrong set:
    every name must be a registered tool, and every tool annotated read-only must be listed.
    """
    name: str = selected_profile()
    if name == FULL_PROFILE:
        return ActiveProfile()
    listed: list[str] = load_profile(name)
    # FastMCP's public listing is async; the registry it reads is this tool manager.
    registered = {tool.name: tool for tool in mcp._tool_manager.list_tools()}  # noqa: SLF001
    unknown: list[str] = sorted(set(listed) - set(registered))
    if unknown:
        raise ToolProfileError(
            f"Tool profile '{name}': {profile_path(name)} names tools this server does not have: {unknown}."
        )
    unlisted_readers: list[str] = sorted(
        tool_name for tool_name, tool in registered.items()
        if tool.annotations is not None and tool.annotations.readOnlyHint and tool_name not in listed
    )
    if unlisted_readers:
        raise ToolProfileError(
            f"Tool profile '{name}': every read-only tool belongs in a profile, but {profile_path(name)} "
            f"leaves out: {unlisted_readers}."
        )
    withheld: frozenset[str] = frozenset(set(registered) - set(listed))
    for tool_name in withheld:
        mcp.remove_tool(tool_name)
    return ActiveProfile(name=name, withheld=withheld)
