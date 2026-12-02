"""Configuration management for Word RL MCP Server."""

from __future__ import annotations

import os
from typing import Any


class Settings:
    """MCP Server configuration loaded from environment variables."""

    def __init__(self) -> None:
        """Initialize settings from environment variables."""
        # RL Backend
        # The one input the server needs: where the Word backend is.  It holds no credential
        # and no user id - the acting user is whoever the backend says the app's user is.
        self.rl_backend_url: str = os.getenv("RL_BACKEND_URL", "http://localhost:8000")

        # Server
        self.mcp_server_name: str = os.getenv("MCP_SERVER_NAME", "Word Document Server")
        self.mcp_transport: str = os.getenv("MCP_TRANSPORT", "stdio")
        self.mcp_log_level: str = os.getenv("MCP_LOG_LEVEL", "INFO")

        # Tool profile: unset, empty or "full" serves every tool; "tasks" serves the tools
        # listed in src/profiles/tasks.json; any other value stops the server (tool_profile.py).
        self.mcp_tool_profile: str = os.getenv("MCP_TOOL_PROFILE", "")

        # HTTP Transport settings
        self.mcp_host: str = os.getenv("MCP_HOST", "0.0.0.0")
        self.mcp_port: int = int(os.getenv("PORT", os.getenv("MCP_PORT", "8000")))
        self.mcp_path: str = os.getenv("MCP_PATH", "/mcp")

    def __repr__(self) -> str:
        """Return string representation of settings."""
        return (
            f"Settings(rl_backend_url='{self.rl_backend_url}', "
            f"mcp_server_name='{self.mcp_server_name}', "
            f"mcp_transport='{self.mcp_transport}', "
            f"mcp_log_level='{self.mcp_log_level}')"
        )


# Global settings instance
settings = Settings()
