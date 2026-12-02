"""TaxJar MCP server entry point (FastMCP).

Run:
    PYTHONPATH=mcp/src python -m taxjar_mcp.server --transport streamable-http --host 0.0.0.0 --port 8001

Served over streamable-HTTP at ``/mcp`` (default port 8001) or over stdio. Every tool, reads
included, talks to the app's own FastAPI backend at ``RL_BACKEND_URL`` — the same routes the web
UI calls — so what it reads is what the UI shows and what it writes is what the UI would have
written. ``RL_BACKEND_URL`` is the server's only input: it needs no credential, no database
file and no configuration file. ``MCP_TOOL_PROFILE`` optionally narrows the tools it lists
(``tool_profile.py``); unset, the server offers every tool.

The server answers behind a reverse proxy with any ``Host`` header (DNS-rebinding protection
is disabled, as in the other in-house servers).
"""

from __future__ import annotations

import argparse
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError

from taxjar_mcp import tool_profile

SERVER_NAME = "taxjar"
STREAMABLE_HTTP_PATH = "/mcp"
DEFAULT_PORT = 8001

INSTRUCTIONS = (
    "This is the practice's TaxJar; the practice workspace has eight applications, each "
    "with its own server: QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "The workspace has its own current date, which is not the terminal's clock: "
    "get_app_status returns it as `current_date`. "
    "The tools cover the TaxJar sales-tax app: the Dashboard (state tiles and to-dos) and "
    "each state's Sales Tax Report, Economic Nexus Insights, the Detailed Analysis report, "
    "the business profile, notification preferences, team members, the states with nexus "
    "and each state's "
    "settings, Filing History, spreadsheet imports and their transactions. A reading tool "
    "returns what its screen shows; where a screen leads on to another one, that is a call "
    "of its own, named in the tool's description — get_dashboard gives the tiles, "
    "get_state_settings the state overview a tile's wrench icon opens, and its `edit_screen` "
    "option the screen an Edit link on that overview opens; get_sales_tax_report takes the "
    "report's tab and filing period. States are given as two-letter codes (e.g. 'CA') or "
    "full names; dates as YYYY-MM-DD or MM/DD/YYYY. Read tools (list_*/get_*) return the ids "
    "the write tools need. Every tool acts as the account's signed-in user, and the app "
    "stamps its own dates on what it saves."
)


def _error_result(message: str) -> mcp_types.ServerResult:
    return mcp_types.ServerResult(
        mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=message)],
            isError=True,
        )
    )


def _argument_problems(tool: Any, arguments: dict[str, Any]) -> list[str]:
    """Explain, per argument, why a call does not match the tool's signature.

    Uses the same pre-parse + Pydantic model FastMCP itself validates with, so anything
    FastMCP would coerce (e.g. a number passed as a string) is still accepted here.
    """
    schema = tool.parameters if isinstance(tool.parameters, dict) else {}
    properties = schema.get("properties", {})
    problems: list[str] = []
    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        valid = ", ".join(sorted(properties)) or "(none)"
        problems.append(f"unknown argument(s) {', '.join(unknown)} — valid arguments are: {valid}")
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


def _patch_call_handler(mcp: FastMCP) -> None:
    """Turn bad calls into readable tool errors instead of Pydantic dumps."""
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
        req.params.arguments = arguments
        problems = _argument_problems(tool, arguments)
        if problems:
            return _error_result(f"Invalid arguments for tool '{name}': " + "; ".join(problems))

        result = await base_handler(req)
        inner = result.root
        if isinstance(inner, mcp_types.CallToolResult) and inner.isError:
            prefix = f"Error executing tool {name}: "
            for block in inner.content:
                if not isinstance(block, mcp_types.TextContent):
                    continue
                text = block.text
                if text.startswith(prefix):
                    text = text[len(prefix):]
                if "validation error" in text and "pydantic" in text.lower():
                    # The arguments were already checked above, so a Pydantic error at this
                    # point is about what the tool produced, not about what the caller sent.
                    text = (
                        f"Tool '{name}' failed internally: its result did not have the "
                        "expected shape. This is a server-side problem, not a problem with "
                        "the arguments."
                    )
                block.text = text
        return result

    low_level.request_handlers[mcp_types.CallToolRequest] = dispatch


def build_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> FastMCP:
    """Create and configure the FastMCP server with every tool registered.

    Raises ``tool_profile.ToolProfileError`` when ``MCP_TOOL_PROFILE`` names no valid profile.
    """
    mcp = FastMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from taxjar_mcp.tools import register_all_tools

    register_all_tools(mcp)
    _patch_call_handler(mcp)
    # The one place a tool profile takes effect: every tool is registered, nothing is served yet.
    tool_profile.apply(mcp)
    return mcp


def main() -> None:
    """CLI entry point — supports stdio and streamable-http transports."""
    parser = argparse.ArgumentParser(description="TaxJar MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="Bind port for streamable-http"
    )
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except tool_profile.ToolProfileError as exc:
        raise SystemExit(f"taxjar-mcp: not starting: {exc}") from None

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
