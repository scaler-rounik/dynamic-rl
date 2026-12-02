"""Environment configuration for the TaxJar MCP server.

The server has exactly one input:

* ``RL_BACKEND_URL`` — base URL of the app's backend API (default ``http://127.0.0.1:8000``).

It holds no credential and reads no file: every tool works through the app's public feature
routes, which need no authentication. The app's "today" (possibly a frozen date) is asked from
the backend (``GET /api/health``), never configured here.

The one other variable, ``MCP_TOOL_PROFILE``, is not an input to any tool: it only selects
which of the tools are listed. It is read in ``tool_profile.py``, with its list file.
"""

from __future__ import annotations

import os

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"


def backend_url() -> str:
    """Base URL of the backend, without a trailing slash."""
    value = (os.environ.get("RL_BACKEND_URL") or "").strip()
    return (value or DEFAULT_BACKEND_URL).rstrip("/")
