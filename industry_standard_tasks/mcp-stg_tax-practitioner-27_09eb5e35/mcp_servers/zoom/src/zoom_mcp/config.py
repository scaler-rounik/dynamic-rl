"""Environment configuration for the superset MCP endpoint.

The endpoint has one input: ``RL_BACKEND_URL``, the base URL of the Zoom app's backend
(default ``http://127.0.0.1:8000``). Everything a tool reads or writes goes through that
backend's HTTP feature routes.

One optional switch sits beside it: ``MCP_TOOL_PROFILE`` chooses how many of the tools are
served (see ``tool_profile``). It selects from the tools; it changes none of them.

It holds **no credential** and reads **no file** outside this package: no ``AUTH_KEYS``, no
``app.config``, no SQLite path, no acting-user variable. The app's feature routes need no
credential; the harness routes that do (``/api/state``, ``/api/schema``, ``/api/sql``, …) are
never called (``client.py`` refuses them). Nor is any path that is not a plain feature route
(``route_problem``, on the path a tool wrote; ``sent_route_problem``, on the path httpx really
sends), so that no id put into a path can turn it into one of them. Who the signed-in user is
comes from the backend (``GET /api/v1/users/me``), never from this process's environment.

The legacy 7-tool clone (``zoom_mcp.server``) does not import this module and is unaffected.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

# Paths only the test harness may use. No tool may call them (SPEC2 rule 2).
PROTECTED_PATHS: tuple[str, ...] = (
    "/api/state",
    "/api/v2/state",
    "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    # The hub's delivery route (runtime-control-hub → app); no page calls it.
    "/api/webhook",
)

# One segment of a feature route's path as a tool writes it: the constant parts ("v1",
# "meetings", "new_list_survey", "host-state") and every id a tool puts into a path (meeting
# numbers, recording / transcript uuids such as "rec-pit-001", survey ids, row ids) are made of
# these characters only.
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+")
# How many times a segment of a path being sent is percent-decoded at most, looking for what a
# proxy or the backend could make of it ('%252e' -> '%2e' -> '.').
_DECODE_ROUNDS = 8


def is_protected_path(path: str) -> bool:
    """True when ``path`` (no query) is one of the harness or hub routes, in any letter case."""
    lowered = path.lower()
    return any(lowered.startswith(p) for p in PROTECTED_PATHS)


def route_problem(path: str) -> str | None:
    """Why no request may be sent to ``path``, or None when it is a plain feature route.

    ``path`` is what a tool passes to ``client.py`` ("/api/v1/meetings/85690725967"), before
    httpx resolves it: queries go in ``params``, never in the path. A '.' or '..' segment, an
    empty one, or a character that httpx, the nginx in front of the backend or the backend could
    turn into one ('%', '\\', '?', '#', a space, a control character, anything outside
    ``_SEGMENT``) would make the request land on another route than the one written - a harness
    route, for instance - so any of them is refused, and so is every harness or hub route itself.
    """
    if is_protected_path(path.split("?", 1)[0]):
        return "it is one of the app's harness or hub routes, which this server never calls"
    if not path.startswith("/api/"):
        return "it is not one of the app's /api routes"
    segments = path[1:].split("/")
    for segment in segments:
        if not segment:
            return "it has an empty path segment"
        if not segment.strip("."):
            return "it has a '.' or '..' path segment"
        if not _SEGMENT.fullmatch(segment):
            return "a path segment holds a character that no route or id of the app has"
    return None


def _decoded(segment: str) -> str | None:
    """A path segment percent-decoded until nothing changes; None when that never happens."""
    for _ in range(_DECODE_ROUNDS):
        plain = unquote(segment, errors="replace")
        if plain == segment:
            return plain
        segment = plain
    return None


def sent_route_problem(raw_path: bytes | str, base_path: bytes | str = "") -> str | None:
    """Why the request httpx is about to send must not leave, or None when it may.

    ``raw_path`` is the target as it goes on the wire (``httpx.URL.raw_path``: dot segments
    already resolved by httpx, percent escapes kept, query included); ``base_path`` the path of
    the backend's base URL. Each segment is percent-decoded until stable, the way the nginx in
    front of the backend decodes it (``%2f`` included); a decoded segment that is empty, only
    dots, or holds '/', '\\', '?', '#' or a control character is refused, and so is a decoded,
    dot-resolved path outside the base URL's ``/api`` or on a harness or hub route.
    """
    if isinstance(raw_path, bytes):
        raw_path = raw_path.decode("ascii", errors="replace")
    if isinstance(base_path, bytes):
        base_path = base_path.decode("ascii", errors="replace")
    base = base_path.rstrip("/")
    path = raw_path.split("?", 1)[0]
    if not path.startswith(base + "/"):
        return "it is outside the app's routes"
    route = path[len(base):]
    segments = route[1:].split("/")
    plain: list[str] = []
    for index, segment in enumerate(segments):
        text = _decoded(segment)
        if text is None:
            return "a path segment is encoded too many times over"
        if not text:
            if index == len(segments) - 1 and index > 0:
                continue  # a trailing slash
            return "it has an empty path segment"
        if not text.strip("."):
            return "it has a '.' or '..' path segment"
        if any(ch in "/\\?#" or ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return "a path segment holds an encoded '/', '\\', '?', '#' or control character"
        plain.append(text)
    resolved = posixpath.normpath("/" + "/".join(plain))
    if not resolved.startswith("/api/"):
        return "it is not one of the app's /api routes"
    if is_protected_path(resolved):
        return "it is one of the app's harness or hub routes, which this server never calls"
    return None

# MCP_TOOL_PROFILE: "full" serves every tool; any other profile is a list kept in profiles/.
FULL_PROFILE = "full"
TOOL_PROFILES: tuple[str, ...] = (FULL_PROFILE, "tasks")
_PROFILES_DIR = Path(__file__).parent / "profiles"


class ConfigError(ValueError):
    """The environment asks for something this server cannot do; it must not start."""


def backend_url() -> str:
    """Base URL of the backend, without a trailing slash."""
    raw = (os.environ.get("RL_BACKEND_URL") or "").strip()
    return (raw or "http://127.0.0.1:8000").rstrip("/")


def tool_profile() -> str:
    """The tool profile asked for by ``MCP_TOOL_PROFILE``: unset or empty means ``full``."""
    raw = (os.environ.get("MCP_TOOL_PROFILE") or "").strip()
    if not raw:
        return FULL_PROFILE
    if raw not in TOOL_PROFILES:
        raise ConfigError(
            f"MCP_TOOL_PROFILE={raw!r} is not a tool profile. Valid values: "
            + ", ".join(repr(name) for name in TOOL_PROFILES)
            + f" (unset or empty means {FULL_PROFILE!r})."
        )
    return raw


def profile_path(profile: str) -> Path:
    """Where the tool list of a profile lives, inside the package."""
    return _PROFILES_DIR / f"{profile}.json"


def profile_tools(profile: str) -> list[str]:
    """The tool names a profile serves, as its list in ``profiles/<profile>.json`` gives them."""
    path = profile_path(profile)
    try:
        with open(path, encoding="utf-8") as f:
            listing: Any = json.load(f)
    except (OSError, ValueError) as exc:
        raise ConfigError(f"tool profile {profile!r}: cannot read {path} ({exc}).") from exc
    names = listing.get("tools") if isinstance(listing, dict) else None
    if (
        not isinstance(listing, dict)
        or listing.get("profile") != profile
        or not isinstance(names, list)
        or not names
        or not all(isinstance(name, str) and name for name in names)
        or len(set(names)) != len(names)
    ):
        raise ConfigError(
            f"tool profile {profile!r}: {path} must be an object with \"profile\": {profile!r} "
            "and \"tools\": a non-empty list of distinct tool names."
        )
    return names
