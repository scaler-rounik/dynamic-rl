"""WhatsApp Business RL app — MCP server entry point (FastMCP).

Serves task-shaped tools that cover what a user can do and read in the WhatsApp
UI. Every tool, reads included, goes through the backend route the UI itself
calls. The server's one input is ``RL_BACKEND_URL``: it holds no credential and
opens no database or configuration file. ``MCP_TOOL_PROFILE=tasks`` narrows the
tools served to the list in ``profiles/tasks.json`` (see ``tool_profile.py``).

Run::

    RL_BACKEND_URL=http://127.0.0.1:8000 PYTHONPATH=mcp/src python -m whatsapp_mcp.server \
        --transport streamable-http --host 0.0.0.0 --port 8001          # served at /mcp
    RL_BACKEND_URL=http://127.0.0.1:8000 PYTHONPATH=mcp/src python -m whatsapp_mcp.server --transport stdio
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ContentBlock, TextContent
from pydantic import ValidationError

from whatsapp_mcp import client
from whatsapp_mcp.tool_profile import ENV_VAR as PROFILE_ENV_VAR
from whatsapp_mcp.tool_profile import FULL, ToolProfileError, active_profile, profile_tools

SERVER_NAME = "whatsapp"
STREAMABLE_HTTP_PATH = "/mcp"

INSTRUCTIONS = (
    "This is the practice's WhatsApp; the practice workspace has eight applications, each with "
    "its own server: QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "The workspace has its own current date, which is not the terminal's clock: list_chats "
    "returns it as `current_time`. "
    "These tools act in the WhatsApp Business web app as its signed-in business owner. "
    "Discover ids first with the list/search/get tools (list_chats, list_contacts, "
    "list_messages, list_labels, ...), then act with the write tools. Ids are opaque "
    "strings: chat ids, message ids (m_...), contact ids, label ids (lbl_...), "
    "audience ids (bl_...), broadcast ids (bc_...), product ids (p_...); take them from a "
    "result, never from a person's name. JIDs look like '<digits>@s.whatsapp.net'. To read "
    "a conversation as evidence: list_messages gives the whole history of a chat (follow "
    "`next_offset` while `has_more` is true), with each message's sender, the message a "
    "reply quotes, reactions and any attachment; search_messages finds a word in every 1:1 "
    "and group chat at once; read_message_attachment returns what an attached file says "
    "(PDF text, spreadsheet cells, the picture itself) and get_message_attachment its "
    "bytes. Results are JSON. A list that takes `limit` says how many records match "
    "(`total`), whether it was cut (`has_more`) and where to continue (`next_offset`); a "
    "list without `limit` returns everything. list_chats, list_messages and "
    "list_message_attachments take `compact=true` for a shorter form of each record, and "
    "read_message_attachment takes `image_max_side` for a smaller copy of a picture. Every "
    "action is performed as the signed-in user at the app's own time; all state is owned "
    "by that user and nothing here reaches outside this app."
)

# Other names callers use for an input, per tool: alias -> the input the schema shows.
INPUT_ALIASES: dict[str, dict[str, str]] = {
    "list_messages": {"query": "contains"},
}


def _apply_aliases(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """``arguments`` with each accepted alias moved to the input it stands for."""
    aliases = INPUT_ALIASES.get(name)
    if not aliases or not any(alias in arguments for alias in aliases):
        return arguments
    out = dict(arguments)
    for alias, target in aliases.items():
        if alias not in out:
            continue
        value = out.pop(alias)
        if target in out and out[target] is not None and value is not None and out[target] != value:
            raise ToolError(
                f"Invalid arguments for {name}: '{alias}' is another name for '{target}'; "
                "give one of them, not two different values."
            )
        if out.get(target) is None:
            out[target] = value
    return out


def _compact_text(result: Any) -> Any:
    """A tool's JSON result with its text block written without indentation.

    FastMCP pretty-prints a structured result into the text block, which adds
    about a third to its size for no information. The value is unchanged: the
    text block still parses to exactly the structured content.
    """
    if not (isinstance(result, tuple) and len(result) == 2):
        return result
    content, structured = result
    if (
        isinstance(structured, dict)
        and isinstance(content, list)
        and len(content) == 1
        and isinstance(content[0], TextContent)
    ):
        text = json.dumps(structured, ensure_ascii=False, separators=(",", ":"))
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:   # a lone surrogate in stored text: escape instead of failing
            text = json.dumps(structured, ensure_ascii=True, separators=(",", ":"))
        return [TextContent(type="text", text=text)], structured
    return result


def _format_validation_error(tool_name: str, exc: ValidationError) -> str:
    """Turn a Pydantic argument error into one actionable sentence per argument."""
    parts: list[str] = []
    for err in exc.errors(include_url=False, include_context=False, include_input=False):
        loc = ".".join(str(p) for p in err.get("loc", ())) or "arguments"
        kind = err.get("type", "")
        msg = str(err.get("msg", "invalid value"))
        if kind == "missing":
            parts.append(f"'{loc}' is required")
        else:
            parts.append(f"'{loc}': {msg}")
    return f"Invalid arguments for {tool_name}: " + "; ".join(parts)


class WhatsAppMCP(FastMCP):
    """FastMCP with argument errors an agent can act on.

    Stock FastMCP reports a bad argument as a raw Pydantic dump (with a
    pydantic.dev URL). Arguments are validated here first so the caller gets
    the argument name and the reason instead, and unknown argument names are
    rejected rather than silently ignored.

    A tool profile (``MCP_TOOL_PROFILE``) can narrow the tools served; a call
    to a tool it leaves out is refused by name.
    """

    tool_profile: str = FULL                        # the profile in force (MCP_TOOL_PROFILE)
    _not_in_profile: frozenset[str] = frozenset()   # registered tools the profile leaves out

    def apply_tool_profile(self) -> None:
        """Serve only the tools of the profile MCP_TOOL_PROFILE asks for.

        Call once, after every tool is registered and before serving. With no
        profile (unset, empty or 'full') nothing changes. Raises
        ``ToolProfileError`` for a value that names no profile, or a profile
        that lists a tool this server does not have.
        """
        profile = active_profile()
        if profile is None:
            return
        keep = set(profile_tools(profile))
        registered = [tool.name for tool in self._tool_manager.list_tools()]
        unknown = sorted(keep - set(registered))
        if unknown:
            raise ToolProfileError(
                f"Tool profile '{profile}' lists tools this server does not have: "
                f"{', '.join(unknown)}."
            )
        left_out = [name for name in registered if name not in keep]
        for name in left_out:
            self.remove_tool(name)
        self.tool_profile = profile
        self._not_in_profile = frozenset(left_out)
        print(
            f"{SERVER_NAME} MCP: tool profile '{profile}' in force, serving "
            f"{len(registered) - len(left_out)} of {len(registered)} tools",
            file=sys.stderr,
        )

    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> Sequence[ContentBlock] | dict[str, Any]:
        if name in self._not_in_profile:
            raise ToolError(
                f"Tool '{name}' is not part of the active tool profile '{self.tool_profile}' "
                f"({PROFILE_ENV_VAR}={self.tool_profile}), so this server does not serve it. "
                "Use tools/list to see the tools that are available."
            )
        client.start_call()
        tool = self._tool_manager.get_tool(name)
        if tool is None:
            raise ToolError(f"Unknown tool '{name}'. Use tools/list to see the available tools.")
        arguments = _apply_aliases(name, arguments or {})
        allowed = set(tool.fn_metadata.arg_model.model_fields)
        unknown = sorted(k for k in arguments if k not in allowed)
        if unknown:
            raise ToolError(
                f"Invalid arguments for {name}: unknown argument(s) {', '.join(unknown)}. "
                f"Accepted arguments: {', '.join(sorted(allowed)) or '(none)'}."
            )
        try:
            tool.fn_metadata.arg_model.model_validate(
                tool.fn_metadata.pre_parse_json(arguments)
            )
        except ValidationError as exc:
            raise ToolError(_format_validation_error(name, exc)) from exc
        return _compact_text(await super().call_tool(name, arguments))


def build_server(host: str = "127.0.0.1", port: int = 8001) -> FastMCP:
    """Create the server and register every tool module."""
    mcp = WhatsAppMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        # Reached through a reverse proxy under an arbitrary Host header.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from whatsapp_mcp.tools import register_all_tools

    register_all_tools(mcp)
    mcp.apply_tool_profile()   # MCP_TOOL_PROFILE: the one place a profile takes effect
    return mcp


def main() -> None:
    """CLI entry point — stdio (default) or streamable-HTTP."""
    parser = argparse.ArgumentParser(description="WhatsApp Business MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except ToolProfileError as exc:
        raise SystemExit(f"{SERVER_NAME} MCP server not started: {exc}") from None

    if args.transport == "streamable-http":
        import uvicorn
        from starlette.middleware.cors import CORSMiddleware

        app = server.streamable_http_app()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["mcp-session-id"],
        )
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
