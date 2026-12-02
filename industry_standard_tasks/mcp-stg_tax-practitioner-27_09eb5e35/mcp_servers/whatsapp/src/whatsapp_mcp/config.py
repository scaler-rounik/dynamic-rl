"""Environment-only configuration for the WhatsApp MCP server.

The server's one required input is the backend URL. It holds no credential and
opens no database or configuration file: every tool, reads included, goes
through the app's open feature routes over HTTP.

* ``RL_BACKEND_URL``          backend base URL (default ``http://127.0.0.1:8000``)
* ``WHATSAPP_PUBLIC_ORIGIN``  origin used when composing channel invite links
  (default ``https://whatsapp.com``)
* ``WHATSAPP_MCP_TIMEOUT``    seconds to wait for one backend response (default 30)
* ``MCP_TOOL_PROFILE``        which tools are served: unset, empty or ``full`` = all of
  them; ``tasks`` = the list in ``profiles/tasks.json`` (see ``tool_profile.py``)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


@dataclass(frozen=True)
class Settings:
    backend_url: str
    public_origin: str
    timeout_seconds: float
    tool_profile: str   # MCP_TOOL_PROFILE as given ("" when unset); checked in tool_profile.py


@lru_cache
def get_settings() -> Settings:
    try:
        timeout = float(_env("WHATSAPP_MCP_TIMEOUT") or 30)
    except ValueError:
        timeout = 30.0
    return Settings(
        backend_url=(_env("RL_BACKEND_URL") or "http://127.0.0.1:8000").rstrip("/"),
        public_origin=(_env("WHATSAPP_PUBLIC_ORIGIN") or "https://whatsapp.com").rstrip("/"),
        timeout_seconds=timeout,
        tool_profile=_env("MCP_TOOL_PROFILE"),
    )
