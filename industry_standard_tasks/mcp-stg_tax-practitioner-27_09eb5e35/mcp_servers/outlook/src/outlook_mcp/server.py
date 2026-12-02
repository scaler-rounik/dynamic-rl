"""Outlook MCP server entry point (FastMCP).

Exposes what a user can do in the Outlook clone's web UI - read and search mail and attached
files, send / reply / forward, drafts, read state, flags, pins, categories, snooze, move /
archive / delete / restore, junk and phishing reports, ignored conversations, folders,
categories, signatures, inbox rules and settings - as typed tools. Every tool, reads included,
goes through the backend's own HTTP routes (``RL_BACKEND_URL``); the server holds no credential
and opens no database. See ``outlook_mcp.client``.

Run:
    PYTHONPATH=mcp/src python -m outlook_mcp.server --transport streamable-http --host 0.0.0.0 --port 7208

Served over stdio (default) or streamable-HTTP at ``/mcp``. ``MCP_TOOL_PROFILE=tasks`` limits
``tools/list`` to the subset in ``profiles/tasks.json`` (see ``outlook_mcp.tool_profile``).
"""

from __future__ import annotations

import argparse
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError

from outlook_mcp import config
from outlook_mcp.tool_profile import ToolProfileError, apply_tool_profile

STREAMABLE_HTTP_PATH = "/mcp"
DEFAULT_PORT = 7208

INSTRUCTIONS = (
    "This is the practice's Outlook; the practice workspace has eight applications, each with its own server: "
    "QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "The workspace has its own current date, which is not the terminal's clock: get_profile returns it "
    "(current_date, current_time). "
    "Everything here is done as the mailbox owner (get_profile). Find mail with list_folders, list_messages (a folder, "
    "newest first, paged) and search_messages (every word of the query must match; there is no OR), read a message "
    "with get_message, a whole conversation with get_conversation, and attached files with get_attachment (PDF / "
    "Excel / Word text, images as pictures). Listing the large Inbox or a full-text search can take the app one to "
    "three minutes; searching by sender, subject or folder is much faster. Rows give message_id and thread_id. "
    "Folders are named by id, name or path such as 'Inbox/AVA Invoices'. Settings pages, inbox rules, signatures "
    "and categories each have their own list / get tool."
)

# Argument names callers reach for because a sibling tool uses them; accepted as well as the
# name the schema shows ({tool: {alias: argument}}). Both given at once is refused.
ARGUMENT_ALIASES: dict[str, dict[str, str]] = {
    "search_messages": {"from": "from_address", "to": "to_address", "cc": "cc_address", "q": "query"},
    "get_conversation": {"conversation_id": "thread_id"},
}


def _without_address(text: str) -> str:
    """Error text as a caller may see it: the backend is named, its address never printed.

    The tools' own messages already say "the Outlook backend"; this covers text this server did
    not write (an exception from a library that quotes the URL it was calling).
    """
    address = config.backend_url()
    for form in (address, address.split("://", 1)[-1]):
        if form:
            text = text.replace(form, "the Outlook backend")
    return text.replace(config.BACKEND_VARIABLE, "the Outlook backend's address")


def _error_result(message: str) -> mcp_types.ServerResult:
    return mcp_types.ServerResult(
        mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=_without_address(message))],
            isError=True,
        )
    )


def _argument_problems(tool: Any, arguments: dict[str, Any]) -> list[str]:
    """Explain, per argument, why a call does not match the tool's signature.

    Uses the same pre-parse + Pydantic model FastMCP itself validates with, so anything FastMCP
    would coerce (a JSON list passed as a string, "5" for an integer) is still accepted.
    """
    schema = tool.parameters if isinstance(tool.parameters, dict) else {}
    properties = schema.get("properties", {})
    problems: list[str] = []
    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        valid = ", ".join(sorted(properties)) or "(none)"
        problems.append(f"unknown argument(s) {', '.join(unknown)} - valid arguments are: {valid}")
    known = {k: v for k, v in arguments.items() if k in properties}
    try:
        tool.fn_metadata.arg_model.model_validate(tool.fn_metadata.pre_parse_json(known))
    except ValidationError as exc:
        for err in exc.errors(include_url=False, include_context=False, include_input=False):
            where = ".".join(str(p) for p in err.get("loc", ()))
            message = str(err.get("msg", "invalid value"))
            if err.get("type") == "missing":
                problems.append(f"missing required argument '{where}'")
            elif where:
                problems.append(f"argument '{where}': {message}")
            else:
                problems.append(message)
    return problems


def _install_call_handler(mcp: FastMCP) -> None:
    """Report bad arguments and tool failures as short, actionable tool errors.

    FastMCP's default wraps a Pydantic ``ValidationError`` (with its documentation URL) into
    the error text; here the arguments are checked first and the problems listed per argument.
    """
    low_level = mcp._mcp_server  # noqa: SLF001
    base_handler = low_level.request_handlers[mcp_types.CallToolRequest]

    async def dispatch(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        name = req.params.name
        tool = mcp._tool_manager._tools.get(name)  # noqa: SLF001
        if tool is None:
            return _error_result(
                f"Unknown tool '{name}'. Call tools/list to see the tools this server offers."
            )
        arguments = dict(req.params.arguments or {})
        for alias, argument in ARGUMENT_ALIASES.get(name, {}).items():
            if alias in arguments:
                if argument in arguments:
                    return _error_result(
                        f"Invalid arguments for tool '{name}': '{alias}' is another name for '{argument}'; "
                        "give one of them."
                    )
                arguments[argument] = arguments.pop(alias)
        for key, value in list(arguments.items()):
            if isinstance(value, float) and value.is_integer():
                arguments[key] = int(value)
        req.params.arguments = arguments

        problems = _argument_problems(tool, arguments)
        if problems:
            return _error_result(f"Invalid arguments for tool '{name}': " + "; ".join(problems))

        result = await base_handler(req)
        inner = result.root
        if getattr(inner, "isError", False):
            prefix = f"Error executing tool {name}: "
            for block in getattr(inner, "content", None) or []:
                text = getattr(block, "text", None)
                if not isinstance(text, str):
                    continue
                if text.startswith(prefix):
                    text = text[len(prefix):]
                if "validation error" in text and "pydantic" in text.lower():
                    text = f"Invalid arguments for tool '{name}'. Check the tool's input schema."
                block.text = _without_address(text)
        return result

    low_level.request_handlers[mcp_types.CallToolRequest] = dispatch


def build_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> FastMCP:
    """Create and configure the Outlook MCP server."""
    mcp = FastMCP(
        "outlook",
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        # Reached through a reverse proxy under whatever Host the deployment uses.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from outlook_mcp.tools import register_all_tools

    register_all_tools(mcp)
    _install_call_handler(mcp)
    # The one place a tool profile is applied: after every tool is registered, before serving.
    apply_tool_profile(mcp)
    return mcp


def main() -> None:
    """CLI entry point - supports stdio and streamable-http transports."""
    parser = argparse.ArgumentParser(description="Outlook MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Bind port for streamable-http")
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except ToolProfileError as exc:
        raise SystemExit(f"outlook-mcp: refusing to start: {exc}") from None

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
        uvicorn.run(app, host=args.host, port=args.port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
