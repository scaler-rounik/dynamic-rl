"""Tool profiles: which of the registered tools the server serves (``MCP_TOOL_PROFILE``).

* unset, empty or ``full`` — every tool, exactly as without a profile;
* ``tasks`` — only the tools named in ``profiles/tasks.json``;
* anything else — the server does not start.

A profile is a list of tool names kept as data next to the code. It is applied
in one place, by ``WhatsAppMCP.apply_tool_profile`` once every tool module has
registered; no tool's behaviour, name, description or schema depends on it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from whatsapp_mcp.config import get_settings

ENV_VAR = "MCP_TOOL_PROFILE"
FULL = "full"
PROFILES = ("tasks",)
PROFILES_DIR = Path(__file__).resolve().parent / "profiles"


class ToolProfileError(RuntimeError):
    """MCP_TOOL_PROFILE names no profile, or a profile's list cannot be used."""


def active_profile() -> Optional[str]:
    """The profile MCP_TOOL_PROFILE asks for; ``None`` when every tool is to be served."""
    value = get_settings().tool_profile
    if value in ("", FULL):
        return None
    if value not in PROFILES:
        raise ToolProfileError(
            f"{ENV_VAR}={value!r} is not a tool profile. Valid values: "
            f"{', '.join((FULL, *PROFILES))} (unset or empty means {FULL})."
        )
    return value


def profile_tools(profile: str) -> list[str]:
    """The tool names listed in ``profiles/<profile>.json``."""
    path = PROFILES_DIR / f"{profile}.json"
    try:
        tools = json.loads(path.read_text(encoding="utf-8"))["tools"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ToolProfileError(
            f"The list of tool profile '{profile}' could not be read from {path} "
            f"({type(exc).__name__}: {exc})."
        ) from exc
    if (
        not isinstance(tools, list)
        or not tools
        or not all(isinstance(name, str) and name for name in tools)
        or len(set(tools)) != len(tools)
    ):
        raise ToolProfileError(
            f"{path}: 'tools' must be a non-empty list of tool names without repeats."
        )
    return tools
